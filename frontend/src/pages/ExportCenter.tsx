import { useEffect, useState } from "react";
import { api, Project } from "../lib/api";
import { Button } from "../components/ui/button";
import { Download, Clock, RefreshCw, X } from "lucide-react";

type Preset = { label: string; width: number; height: number; fps: number };

const PRESETS: Preset[] = [
  { label: "1080p × 1920 @ 30fps", width: 1080, height: 1920, fps: 30 },
  { label: "720p × 1280 @ 30fps", width: 720, height: 1280, fps: 30 },
];

export default function ExportCenterPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [clips, setClips] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [projectId, setProjectId] = useState("");
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [applying, setApplying] = useState<Set<string>>(new Set());
  const [clipPresets, setClipPresets] = useState<Record<string, Preset>>({});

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

  useEffect(() => {
    if (!projectId) return;
    api.listJobs(projectId)
      .then((js) => setJobs(js.filter((j) => j.type === "RENDER_CLIP")))
      .catch(() => setJobs([]));
  }, [projectId]);

  // map clip_id -> latest render job
  const jobByClip = new Map<string, any>();
  jobs.forEach((j) => {
    const cid = (j.result || {}).clip_id;
    if (cid) {
      const prev = jobByClip.get(cid);
      if (!prev || (j.created_at || "") > (prev.created_at || "")) jobByClip.set(cid, j);
    }
  });

  const toggle = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id); else next.add(id);
    setSelectedIds(next);
  };
  const toggleAll = () => {
    if (selectedIds.size === clips.length) setSelectedIds(new Set());
    else setSelectedIds(new Set(clips.map((c) => c.id)));
  };

  const presetsForSelected = (p: Preset) => {
    setClipPresets((prev) => {
      const next = { ...prev };
      clips.filter((c) => selectedIds.has(c.id)).forEach((c) => { next[c.id] = p; });
      return next;
    });
  };

  async function applyPresetToSelected() {
    const first = Array.from(selectedIds)[0];
    const p = clipPresets[first || ""];
    if (!p) return;
    setApplying((s) => new Set(s));
    for (const c of clips.filter((c) => selectedIds.has(c.id))) {
      try {
        await api.updateClip(c.id, { width: p.width, height: p.height, fps: p.fps, settings: c.settings || {} });
        await api.rerenderClip(c.id);
      } catch { /* continue */ }
    }
    setApplying(new Set());
    setSelectedIds(new Set());
  }

  async function rerenderSelected() {
    for (const c of clips.filter((c) => selectedIds.has(c.id))) {
      try { await api.rerenderClip(c.id); } catch { /* continue */ }
    }
    setSelectedIds(new Set());
  }

  async function cancelSelected() {
    for (const j of jobs) {
      const cid = (j.result || {}).clip_id;
      if (cid && selectedIds.has(cid)) {
        try { await api.cancelJob(j.id); } catch { /* continue */ }
      }
    }
    setSelectedIds(new Set());
  }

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
          <label htmlFor="export-project" className="text-sm font-medium">Project</label>
          <select id="export-project"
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
      {projectId !== "" && (
        <div className="panel p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-muted-foreground">Render queue</span>
              {loading && <span className="text-xs">Loading…</span>}
            </div>
            <div className="flex items-center gap-2">
              {selectedIds.size > 0 && (
                <Button size="sm" variant="outline" onClick={rerenderSelected} disabled={applying.size > 0}>
                  <RefreshCw className="w-3 h-3" /> Rerender {selectedIds.size}
                </Button>
              )}
              {selectedIds.size > 0 && (
                <Button size="sm" variant="outline" onClick={cancelSelected} disabled={applying.size > 0}>
                  <X className="w-3 h-3" /> Cancel {selectedIds.size}
                </Button>
              )}
              {selectedIds.size > 0 && (
                <Button size="sm" onClick={applyPresetToSelected} disabled={applying.size > 0}>
                  Apply preset →
                </Button>
              )}
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="export-table w-full text-left border-collapse">
              <thead>
                <tr className="border-b text-xs text-muted-foreground">
                  <th className="pb-2 pr-2">
                    <input
                      type="checkbox"
                      checked={clips.length > 0 && selectedIds.size === clips.length}
                      aria-label="Select all clips"
                      onChange={toggleAll}
                      className="w-3 h-3 rounded border-input"
                    />
                  </th>
                  <th className="pb-2">Clip</th>
                  <th className="pb-2">Project</th>
                  <th className="pb-2">Preset</th>
                  <th className="pb-2">Size</th>
                  <th className="pb-2">FPS</th>
                  <th className="pb-2">Status</th>
                  <th className="pb-2">Progress</th>
                  <th className="pb-2">Export</th>
                </tr>
              </thead>
                            <tbody>
                {clips.map((c) => {
                  const job = jobByClip.get(c.id);
                  const status = job?.status || c.status;
                  const progress = job?.progress ?? 0;
                  const preset = clipPresets[c.id] || PRESETS[0];
                  const sel = selectedIds.has(c.id);
                  return (
                    <tr key={c.id} className={`border-b last:border-0 ${sel ? "bg-primary/5" : ""}`}>
                      <td className="py-2 pr-2">
                        <input
                          type="checkbox"
                          checked={sel}
                          aria-label={"Select clip at "+c.start_time+" seconds"}
                          onChange={() => toggle(c.id)}
                          className="w-3 h-3 rounded border-input"
                        />
                      </td>
                      <td className="py-2 text-sm break-words" title={c.output_path||""}>{c.output_path?.split(/[/\\]/).pop() || "pending"}</td>
                      <td className="py-2 text-xs text-muted-foreground">{c.output_path?.split(/[/\\]/).slice(-2)[0] || "Preparing"}</td>
                      <td className="py-2">
                        <select
                          value={preset.label}
                          aria-label={"Render preset at "+c.start_time+" seconds"}
                          onChange={(e) => {
                            const p = PRESETS.find((x) => x.label === e.target.value);
                            if (p) setClipPresets((prev) => ({ ...prev, [c.id]: p }));
                          }}
                          className="border border-input rounded bg-background px-2 py-1 text-xs w-40 focus:outline-none focus:ring-1 focus:ring-primary"
                        >
                          {PRESETS.map((p) => (
                            <option key={p.label} value={p.label}>{p.label}</option>
                          ))}
                        </select>
                      </td>
                      <td className="py-2 text-sm">{c.width}×{c.height}</td>
                      <td className="py-2 text-sm">{c.fps}</td>
                      <td className="py-2 text-xs">
                        {status === "rendered" ? (
                          <span className="text-success">rendered</span>
                        ) : status === "failed" ? (
                          <span className="text-destructive">failed</span>
                        ) : (
                          <span className="text-muted-foreground">{status}</span>
                        )}
                      </td>
                      <td className="py-2">
                        <div className="w-full bg-secondary rounded-full h-1.5">
                          <div className="bg-primary h-1.5 rounded-full" style={{ width: `${progress}%` }} />
                        </div>
                        <span className="text-[10px] text-muted-foreground">{progress}%</span>
                      </td>
                      <td className="py-2">
                        {c.output_path ? (
                          <a download href={"/api/data/projects/"+c.project_id+"/clips/"+c.id+".mp4"} className="flex items-center gap-1 text-primary underline underline-offset-4 text-sm">
                            <Download className="w-3 h-3" /> Download
                          </a>
                        ) : status === "failed" ? (
                          <Button aria-label="Retry render" size="sm" variant="destructive" onClick={() => api.rerenderClip(c.id)}>
                            <RefreshCw className="w-3 h-3" />
                          </Button>
                        ) : (
                          <span className="text-muted-foreground flex items-center gap-1 text-sm"><Clock className="w-3 h-3" /> Pending</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {clips.length === 0 && (
                  <tr>
                    <td colSpan={9} className="py-4 text-muted-foreground text-center">No clips yet.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {selectedIds.size > 0 && (
            <div className="mt-3 p-3 bg-primary/5 border border-primary/10 rounded">
              <div className="flex items-center justify-between">
                <span className="text-sm font-medium">{selectedIds.size} clip(s) selected</span>
                <div className="flex items-center gap-2">
                  <label className="text-xs text-muted-foreground">Preset</label>
                  <select
                    value={
                      (() => {
                        const first = Array.from(selectedIds)[0] || "";
                        const cur = clipPresets[first]?.label || PRESETS[0].label;
                        return cur;
                      })()
                    }
                    onChange={(e) => {
                      const p = PRESETS.find((x) => x.label === e.target.value);
                      if (p) presetsForSelected(p);
                    }}
                    className="border border-input rounded bg-background px-2 py-1 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {PRESETS.map((p) => (
                      <option key={p.label} value={p.label}>{p.label}</option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
