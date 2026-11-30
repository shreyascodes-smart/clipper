import { useEffect, useState } from "react";
import { api, Project } from "../lib/api";
import { Download, Clock } from "lucide-react";

export default function ExportCenterPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [clips, setClips] = useState<any[]>([]);
  const [projectId, setProjectId] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.listProjects().then(setProjects).catch(() => {});
  }, []);

  useEffect(() => {
    if (!projectId) return;
    setLoading(true);
    api.listClips(projectId)
      .then(setClips)
      .catch(() => setClips([]))
      .finally(() => setLoading(false));
  }, [projectId]);

  if (projects.length === 0) {
    return (
      <div className="space-y-6 panel p-6">
        <h2 className="text-xl font-semibold">Export Center</h2>
        <p className="text-muted-foreground">No projects yet. Create one in <span className="font-semibold">New Project</span> to get started.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Export Center</h2>
      <div className="panel p-4">
        <div className="flex items-center gap-3">
          <label className="text-sm font-medium">Project</label>
          <select
            className="border border-input rounded bg-background px-3 py-2 w-72 focus:outline-none focus:ring-1 focus:ring-primary"
            value={projectId}
            onChange={(e) => setProjectId(e.target.value)}
          >
            <option value="">Select a project…</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.status})
              </option>
            ))}
          </select>
        </div>
      </div>
      {projectId && (
        <div className="panel p-4">
          <div className="flex items-center justify-between mb-3">
            <span className="text-sm font-semibold text-muted-foreground">Clips</span>
            {loading && <span className="text-xs">Loading…</span>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b text-xs text-muted-foreground">
                  <th className="pb-2">Clip</th>
                  <th className="pb-2">Size</th>
                  <th className="pb-2">FPS</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">Export</th>
                </tr>
              </thead>
              <tbody>
                {clips.map((c) => (
                  <tr key={c.id} className="border-b last:border-0">
                    <td className="py-2 text-sm font-mono">{c.output_path?.split(/[/\\]/).pop() || "pending"}</td>
                    <td className="py-2 text-sm">{c.width}×{c.height}</td>
                    <td className="py-2 text-sm">{c.fps}</td>
                    <td className="py-2 text-xs">{c.status}</td>
                    <td className="py-2">
                      {c.output_path ? (
                        <a href={c.output_path} target="_blank" rel="noopener" className="flex items-center gap-2 text-primary underline underline-offset-4">
                          <Download className="w-3 h-3" /> Download MP4
                        </a>
                      ) : (
                        <span className="text-muted-foreground flex items-center gap-2"><Clock className="w-3 h-3" /> —</span>
                      )}
                    </td>
                  </tr>
                ))}
                {clips.length === 0 && <tr><td colSpan={5} className="py-4 text-muted-foreground text-center">No clips yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
