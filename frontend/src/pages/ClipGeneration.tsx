import { useEffect, useState } from "react";
import { useParams, useSearchParams, useNavigate } from "react-router-dom";
import { api, Clip } from "../lib/api";
import { Button } from "../components/ui/button";
import { Film, RefreshCw, X } from "lucide-react";

export default function ClipGenerationPage() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const candsParam = searchParams.get("cands") || "";
  const candidateIds = candsParam.split(",").filter(Boolean);
  const [jobs, setJobs] = useState<{ clip_id: string; job_id: string; status: string; progress: number }[]>([]);
  const [created, setCreated] = useState(false);
  const [clips, setClips] = useState<Clip[]>([]);
  const [cancelling, setCancelling] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!created && candidateIds.length) {
      createClips();
    }
  }, [created, candidateIds, id]);

  useEffect(() => {
    let t: any;
    const load = async () => {
      const rows = await api.listClips(id!);
      setClips(rows);
      const jb = await api.listJobs(id!);
      const renderJobs = jb.filter((j) => j.type === "RENDER_CLIP").sort((a, b) =>
        (a.created_at || "").localeCompare(b.created_at || "")
      );
      // match each render job to its produced clip by creation order
      const mapped = renderJobs.map((j, idx) => ({
        clip_id: rows[idx]?.id || j.id,
        job_id: j.id,
        status: j.status,
        progress: j.progress,
      }));
      setJobs(mapped);
      t = setTimeout(load, 2000);
    };
    load();
    return () => clearTimeout(t);
  }, [id]);

  async function createClips() {
    const clipIds: string[] = [];
    for (const cid of candidateIds) {
      const cands = await api.listCandidates(id!);
      const c = cands.find((x) => x.id === cid);
      if (!c) continue;
      const res = await api.createClip({
        project_id: id,
        candidate_id: c.id,
        start_time: c.start_time,
        end_time: c.end_time,
        width: 1080,
        height: 1920,
        fps: 30,
      });
      clipIds.push(res.clip_id);
    }
    // seed jobs so the progress list shows immediately
    setJobs(clipIds.map((cid) => ({ clip_id: cid, job_id: "", status: "QUEUED", progress: 0 })));
    setCreated(true);
  }

  async function cancelJob(jobId: string) {
    setCancelling((s) => new Set([...s, jobId]));
    try {
      await api.cancelJob(jobId);
    } finally {
      setCancelling((s) => { const n = new Set(s); n.delete(jobId); return n; });
    }
  }

  async function rerenderClip(clipId: string) {
    try {
      await api.rerenderClip(clipId);
    } catch (e) {
      // job may already exist; refresh will pick it up
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold">Generate Clips</h2>
          <p className="text-muted-foreground">Rendering {candidateIds.length} selected clip(s) simultaneously.</p>
        </div>
      </div>

      {!created && candidateIds.length > 0 && (
        <div className="rounded bg-blue-900/20 border border-blue-500/30 p-4 text-blue-400">
          Queuing renders for {candidateIds.length} clips…
        </div>
      )}

      <div className="grid gap-3">
        {jobs.map((j) => (
          <div key={j.job_id} className="panel p-4 border border-border flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Film className="w-5 h-5 text-muted-foreground" />
              <div>
                <div className="text-sm font-mono">{j.job_id.slice(0, 8)}</div>
                <div className="text-xs text-muted-foreground">Clip render</div>
              </div>
            </div>
            <div className="flex-1 max-w-xs mx-4">
              <div className="flex justify-between text-xs text-muted-foreground mb-1">
                <span>{j.status}</span>
                <span>{j.progress}%</span>
              </div>
              <div className="w-full bg-secondary rounded-full h-2">
                <div className="bg-primary h-2 rounded-full" style={{ width: `${j.progress}%` }} />
              </div>
            </div>
            <div className="flex items-center gap-2 text-right">
              {j.status === "COMPLETED" && (
                <Button size="sm" variant="outline" onClick={() => navigate(`/clips/${j.clip_id}/editor`)}>
                  Open editor
                </Button>
              )}
              {(j.status === "QUEUED" || j.status === "RENDERING" || j.status === "DOWNLOADING" || j.status === "TRANSCRIBING" || j.status === "ANALYZING" || j.status === "RANKING") && (
                <Button size="sm" variant="outline" onClick={() => cancelJob(j.job_id)} disabled={cancelling.has(j.job_id)}>
                  {cancelling.has(j.job_id) ? <X className="w-3 h-3" animate-spin /> : <X className="w-3 h-3" />} Cancel
                </Button>
              )}
              {j.status === "FAILED" && (
                <Button size="sm" variant="destructive" onClick={() => j.clip_id && rerenderClip(j.clip_id)}>
                  <RefreshCw className="w-3 h-3" /> Retry
                </Button>
              )}
            </div>
          </div>
        ))}
        {jobs.length === 0 && created && <div className="text-muted-foreground">No render jobs yet.</div>}
      </div>

      <div className="panel p-4">
        <div className="text-xs font-semibold text-muted-foreground uppercase mb-3">Finished clips</div>
        <div className="grid gap-2">
          {clips.filter((c) => c.status === "rendered").map((c) => (
            <div key={c.id} className="flex items-center justify-between p-2 bg-secondary/30 rounded">
              <div className="text-sm font-mono">{c.output_path?.split(/[/\\]/).pop()}</div>
              <div className="text-xs text-muted-foreground">{c.width}×{c.height} @ {c.fps}fps • {c.duration.toFixed(1)}s</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
