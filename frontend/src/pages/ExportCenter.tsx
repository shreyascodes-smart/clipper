import { useEffect, useState } from "react";
import { api } from "../lib/api";

export default function ExportCenterPage() {
  const [clips, setClips] = useState<any[]>([]);
  const [projectId, setProjectId] = useState("");

  useEffect(() => {
    load();
  }, [projectId]);

  async function load() {
    if (!projectId) return;
    const rows = await api.listClips(projectId);
    setClips(rows);
  }

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Export Center</h2>
      <div className="panel p-4">
        <label className="text-sm mr-3">Project</label>
        <input
          className="border border-input rounded px-2 py-1 bg-background w-48"
          placeholder="project id"
          value={projectId}
          onChange={(e) => setProjectId(e.target.value)}
        />
      </div>
      <div className="panel p-4">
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
                    <a href={c.output_path} target="_blank" rel="noopener" className="text-primary underline underline-offset-4">Download MP4</a>
                  ) : (
                    <span className="text-muted-foreground">—</span>
                  )}
                </td>
              </tr>
            ))}
            {clips.length === 0 && <tr><td colSpan={5} className="py-4 text-muted-foreground text-center">No clips yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
