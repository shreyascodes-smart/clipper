import { useEffect, useState } from "react";
import { api } from "../lib/api";

export default function ProviderDashboardPage() {
  const [status, setStatus] = useState<any>(null);
  const [usage, setUsage] = useState<any[]>([]);

  useEffect(() => {
    Promise.all([api.providers(), api.usage()]).then(([s, u]) => { setStatus(s); setUsage(u); });
  }, []);

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">AI Providers & Usage</h2>
      <div className="panel p-6">
        <div className="mb-4">
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={status?.global_enabled}
              disabled
              className="form-checkbox"
            />
            Cloud AI enabled (global)
          </label>
          <p className="text-xs text-muted-foreground mt-1">Default spend limit: ₹0. Cloud providers are opt-in only.</p>
        </div>
        <table className="w-full text-left border-collapse mb-6">
          <thead>
            <tr className="border-b text-xs text-muted-foreground">
              <th className="pb-2">Provider</th>
              <th className="pb-2">Enabled</th>
              <th className="pb-2">Key configured</th>
              <th className="pb-2">Model</th>
            </tr>
          </thead>
            <tbody>
            {status?.providers ? Object.entries(status.providers).map(([k, v]) => (
              <tr key={k} className="border-b last:border-0">
                <td className="py-2 text-sm">{k}</td>
                <td className="py-2 text-xs">{String(v)}</td>
                <td className="py-2 text-xs">{status.configured?.[k] ? "yes" : "no"}</td>
                <td className="py-2 text-xs text-muted-foreground">—</td>
              </tr>
            )) : null}
            </tbody>
        </table>
        <div>
          <label className="text-xs font-semibold text-muted-foreground uppercase mb-2">Usage (this session)</label>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b text-xs text-muted-foreground">
                <th className="pb-2">Provider</th>
                <th className="pb-2">Requests</th>
                <th className="pb-2">In tokens</th>
                <th className="pb-2">Out tokens</th>
                <th className="pb-2">Est. cost (₹)</th>
              </tr>
            </thead>
            <tbody>
              {usage.map((u) => (
                <tr key={u.provider} className="border-b last:border-0">
                  <td className="py-2 text-sm">{u.provider}</td>
                  <td className="py-2 text-sm">{u.total_requests}</td>
                  <td className="py-2 text-sm">{u.total_input_tokens}</td>
                  <td className="py-2 text-sm">{u.total_output_tokens}</td>
                  <td className="py-2 text-sm">{u.estimated_cost_inr.toFixed(2)}</td>
                </tr>
              ))}
              {usage.length === 0 && <tr><td colSpan={5} className="py-4 text-muted-foreground text-center">No cloud API usage — all processing is local.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
