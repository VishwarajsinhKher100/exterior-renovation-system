import { useEffect, useState } from "react";
import { checkBackendHealth } from "../services/api";

export default function HomePage() {
  const [status, setStatus] = useState("Checking backend...");

  useEffect(() => {
    checkBackendHealth()
      .then((res) => setStatus(`Connected: ${res.message ?? res.status}`))
      .catch(() => setStatus("Backend unreachable (check Uvicorn & CORS)"));
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-bold text-slate-900">Project Dashboard</h1>
      <div className="rounded border bg-white p-4 text-sm text-slate-700">
        API Status: <span className="font-medium">{status}</span>
      </div>
    </section>
  );
}
