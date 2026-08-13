"""CognoDB connection lifecycle.

One :class:`GraphClient` per process, holding one ``AsyncDriver``. The driver
maintains its own connection pool and is safe to share across requests; creating
one per request would exhaust the free tier's connection budget and pay a TLS
handshake on every call.

Two deliberate choices worth explaining:

1. **The application starts even when the database is down.** ``connect()``
   constructs the driver (a local operation) and probes connectivity, but a
   failed probe is logged, not fatal. The process stays up, ``/api/health``
   reports the degradation, and data routes return 503. A container that
   refuses to boot because a dependency is down fails its platform health
   check and gets restart-looped, which is strictly worse.

2. **Timeouts are enforced with ``asyncio.wait_for``** rather than Cypher
   transaction timeouts. CognoDB is not Neo4j and need not honour server-side
   transaction timeout semantics identically; a client-side deadline is a
   guarantee we control, so a slow query can never pin a request open.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from neo4j import READ_ACCESS, WRITE_ACCESS, AsyncDriver, AsyncGraphDatabase, Record
from neo4j.exceptions import AuthError, Neo4jError, ServiceUnavailable, SessionExpired

from app.config import Settings
from app.errors import DatabaseUnavailableError, QueryFailedError, QueryTimeoutError

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS = 10.0
ACQUISITION_TIMEOUT_SECONDS = 15.0
RETRY_WINDOW_SECONDS = 4.0

# How long to fail fast after a connection failure, before probing again.
#
# The driver retries with exponential backoff, so with the database down a
# single query spends several seconds failing. A page that issues four requests
# would take half a minute to show its error state. Once one request has proven
# the database is unreachable, the rest fail immediately for a short window
# instead of each repeating the same discovery.
UNAVAILABLE_COOLDOWN_SECONDS = 5.0

# The free c0 instance permits 200 connections. A single web process has no need
# for a large share of them, and a smaller pool surfaces leaks faster.
MAX_POOL_SIZE = 20


class GraphClient:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._driver: AsyncDriver | None = None
        self._last_error: str | None = None
        self._unavailable_until: float = 0.0

    # -- lifecycle ---------------------------------------------------------

    async def connect(self) -> None:
        self._driver = AsyncGraphDatabase.driver(
            self._settings.cognodb_uri,
            auth=(self._settings.cognodb_user, self._settings.cognodb_password),
            max_connection_pool_size=MAX_POOL_SIZE,
            connection_timeout=CONNECT_TIMEOUT_SECONDS,
            connection_acquisition_timeout=ACQUISITION_TIMEOUT_SECONDS,
            max_transaction_retry_time=RETRY_WINDOW_SECONDS,
        )
        ok, error = await self.verify()
        if ok:
            logger.info("Connected to CognoDB at %s", self._settings.redacted_uri())
        else:
            logger.warning(
                "CognoDB unreachable at %s (%s). Serving in degraded mode.",
                self._settings.redacted_uri(),
                error,
            )

    async def close(self) -> None:
        if self._driver is not None:
            await self._driver.close()
            self._driver = None

    async def verify(self) -> tuple[bool, str | None]:
        """Probe connectivity. Never raises — returns the failure instead.

        Deliberately bypasses the cooldown: this is the probe that closes the
        circuit again, so it must be allowed through while queries are not.
        """
        if self._driver is None:
            return False, "Driver not initialised."
        try:
            await asyncio.wait_for(
                self._driver.verify_connectivity(), timeout=CONNECT_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            self._last_error = "Timed out while connecting."
        except AuthError:
            # Distinguished because the fix is different: the instance is up,
            # the credentials are wrong.
            self._last_error = "Authentication failed — check COGNODB_USER and COGNODB_PASSWORD."
        except Exception as exc:
            self._last_error = f"{type(exc).__name__}: {exc}"
        else:
            self._last_error = None
            self._unavailable_until = 0.0
            return True, None

        self._unavailable_until = time.monotonic() + UNAVAILABLE_COOLDOWN_SECONDS
        return False, self._last_error

    @property
    def last_error(self) -> str | None:
        return self._last_error

    def _mark_unavailable(self, error: str) -> None:
        self._last_error = error
        self._unavailable_until = time.monotonic() + UNAVAILABLE_COOLDOWN_SECONDS

    @property
    def _cooling_down(self) -> bool:
        return time.monotonic() < self._unavailable_until

    # -- queries -----------------------------------------------------------

    async def read(self, query: str, params: dict[str, Any] | None = None) -> list[Record]:
        return await self._execute(query, params, READ_ACCESS)

    async def write(self, query: str, params: dict[str, Any] | None = None) -> list[Record]:
        return await self._execute(query, params, WRITE_ACCESS)

    async def _run_once(
        self, query: str, params: dict[str, Any] | None, access_mode: str
    ) -> list[Record]:
        """Run one statement in an auto-commit transaction.

        Deliberately not ``driver.execute_query``, which wraps the statement in
        a managed transaction and so pays a BEGIN and a COMMIT round trip on top
        of the query itself. Every statement in this application is a single
        self-contained read, which auto-commit expresses exactly.

        Measured against the CognoDB instance, where the round trip dominates
        everything: 518 ms via ``execute_query`` against 258 ms here — precisely
        the extra round trip. What ``execute_query`` provides in exchange is
        automatic retry, which :meth:`_execute` supplies directly.
        """
        assert self._driver is not None
        async with self._driver.session(
            database=self._settings.cognodb_database, default_access_mode=access_mode
        ) as session:
            result = await session.run(query, params or {})
            # Drained inside the session: the records are streamed, and the
            # cursor dies with the session.
            return [record async for record in result]

    async def _execute(
        self, query: str, params: dict[str, Any] | None, access_mode: str
    ) -> list[Record]:
        if self._driver is None:
            raise DatabaseUnavailableError()
        if self._cooling_down:
            raise DatabaseUnavailableError()

        last_connection_error: Exception | None = None

        # One retry, for a connection dropped between requests — the case the
        # driver's own managed-transaction retry would have covered.
        for attempt in range(2):
            try:
                records = await asyncio.wait_for(
                    self._run_once(query, params, access_mode),
                    timeout=self._settings.query_timeout_seconds,
                )
            except asyncio.TimeoutError as exc:
                logger.warning(
                    "Query exceeded %ss deadline", self._settings.query_timeout_seconds
                )
                raise QueryTimeoutError() from exc
            except (ServiceUnavailable, SessionExpired) as exc:
                last_connection_error = exc
                if attempt == 0:
                    logger.info("Connection lost, retrying once: %s", exc)
                    await asyncio.sleep(0.25)
                    continue
                break
            except AuthError as exc:
                self._mark_unavailable("Authentication failed.")
                raise DatabaseUnavailableError(
                    "Authentication against the graph database failed. "
                    "Check COGNODB_PASSWORD."
                ) from exc
            except Neo4jError as exc:
                # A malformed or unsupported query is our bug, not a user error —
                # log the detail server-side and return something generic.
                logger.exception("Cypher execution failed: %s", exc)
                raise QueryFailedError() from exc
            else:
                self._last_error = None
                self._unavailable_until = 0.0
                return records

        self._mark_unavailable(f"{type(last_connection_error).__name__}: {last_connection_error}")
        logger.warning("Lost connection to CognoDB: %s", last_connection_error)
        raise DatabaseUnavailableError() from last_connection_error
