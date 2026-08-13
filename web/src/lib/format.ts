/** Percentages carry meaning to two decimals here — 48.98% is not 49%. */
export function percent(value: number, places = 2): string {
  const rounded = Number(value.toFixed(places));
  return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(places)}%`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return parsed.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function chain(names: string[], separator = " → "): string {
  return names.join(separator);
}

/**
 * Render a cycle's members as a loop.
 *
 * The API returns each member of a cycle once, as an open chain. Repeating the
 * origin at the end is what makes it read as circular rather than as a list.
 */
export function closedChain(names: string[], separator = " → "): string {
  if (names.length === 0) return "";
  return [...names, names[0]].join(separator);
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

/** Country code to flag emoji, for a compact jurisdiction marker. */
export function flag(code: string | null | undefined): string {
  if (!code || code.length !== 2) return "";
  const base = 0x1f1e6;
  return String.fromCodePoint(
    ...[...code.toUpperCase()].map((char) => base + char.charCodeAt(0) - 65),
  );
}
