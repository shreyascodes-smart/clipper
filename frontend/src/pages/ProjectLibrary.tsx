import { useEffect, useState } from "react";
import { api } from "../lib/api";

export default function ProjectLibraryPage() {
  const query=new URLSearchParams(window.location.search).get("q")?.toLowerCase()||"";
  const [projects, setProjects] = useState<any[]>([]);

  useEffect(() => {
    api.listProjects().then(items=>setProjects(items.filter(p=>p.name.toLowerCase().includes(query))));
  }, []);

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Project Library</h2>
      <div className="panel p-4">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b text-xs text-muted-foreground">
              <th className="pb-2">Project</th>
              <th className="pb-2">Source</th>
              <th className="pb-2">Duration</th>
              <th className="pb-2">Status</th>
              <th className="pb-2">Open</th>
            </tr>
          </thead>
          <tbody>
            {projects.map((p) => (
              <tr key={p.id} className="border-b last:border-0">
                <td className="py-2 text-sm">{p.name}</td>
                <td className="py-2 text-xs text-muted-foreground">{p.source_url || "uploaded"}</td>
                <td className="py-2 text-sm font-mono">{p.source_duration != null ? p.source_duration.toFixed(1) + "s" : "—"}</td>
                <td className="py-2 text-xs">{p.status}</td>
                <td className="py-2">
                  <a href={`/projects/${p.id}/analysis`} className="text-primary underline underline-offset-4">Analysis</a>
                  {" | "}
                  <a href={`/projects/${p.id}/candidates`} className="text-primary underline underline-offset-4">Moments</a>
                </td>
              </tr>
            ))}
            {projects.length === 0 && <tr><td colSpan={5} className="py-4 text-muted-foreground text-center">No matching projects.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
