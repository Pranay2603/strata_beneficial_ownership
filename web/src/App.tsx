import { Link, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { EmptyState } from "./components/States";
import { Company } from "./pages/Company";
import { Compare } from "./pages/Compare";
import { Home } from "./pages/Home";
import { Insights } from "./pages/Insights";
import { Person } from "./pages/Person";

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/company/:companyId" element={<Company />} />
        <Route path="/person/:personId" element={<Person />} />
        <Route path="/compare" element={<Compare />} />
        <Route path="/insights" element={<Insights />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  );
}

function NotFound() {
  return (
    <div className="card">
      <EmptyState
        title="Page not found"
        detail="That address does not match anything in this application."
        action={
          <Link to="/" className="btn btn-secondary">
            Back to search
          </Link>
        }
      />
    </div>
  );
}
