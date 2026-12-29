import { useEffect, useState, useRef } from "react";
import { useParams } from "react-router-dom";
import { api, Candidate, Project } from "../lib/api";
import { Button } from "../components/ui/button";
import { ThumbsDown, Clock, Play, Pause, X, Volume2, VolumeX, SkipBack, SkipForward } from "lucide-react";

export default function RankedMomentsPage() {
  const { id } = useParams();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [project, setProject] = useState<Project | null>(null);
  const [preview, setPreview] = useState<{ candidate: Candidate; playing: boolean; currentTime: number; volume: number; muted: boolean } | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const [titleStatus,setTitleStatus]=useState("")
  async function useTitle(c:Candidate,title:string){
    try {
      await api.updateCandidate(id!,c.id,{title})
      setCandidates(rows=>rows.map(row=>row.id===c.id?{...row,title}:row))
      setTitleStatus("Title saved for moment #"+c.rank+". The video and its opening are unchanged.")
    } catch {setTitleStatus("Could not save the title. Try again.")}
  }

  useEffect(() => {
    let stopped=false;
    let t: any;
    const load = async () => {
      const rows = await api.listCandidates(id!);
      setCandidates(rows.filter(c=>!c.rejected));
      try {
        const p = await api.getProject(id!);
        setProject(p);
      } catch { /* project fetch may fail */ }
      setLoading(false);
      if(!stopped)t = setTimeout(load, 3000);
    };
    load();
    return () => {stopped=true;clearTimeout(t)};
  }, [id]);

  const toggle = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id); else next.add(id);
    setSelectedIds(next);
  };

  const openPreview = (c: Candidate) => {
    setPreview({ candidate: c, playing: true, currentTime: c.start_time, volume: 1, muted: false });
  };

  const closePreview = () => {
    setPreview(null);
  };

  const togglePreviewPlay = () => {
    if (!preview) return;
    setPreview({ ...preview, playing: !preview.playing });
    const v = videoRef.current;
    if (v) { if (preview.playing) v.pause(); else v.play().catch(() => {}); }
  };

  const skipPreview = (delta: number) => {
    if (!preview) return;
    const v = videoRef.current;
    if (v) {
      v.currentTime = Math.max(preview.candidate.start_time, Math.min(preview.candidate.end_time, v.currentTime + delta));
      setPreview({ ...preview, currentTime: v.currentTime });
    }
  };

  const togglePreviewMute = () => {
    if (!preview) return;
    setPreview({ ...preview, muted: !preview.muted });
    const v = videoRef.current;
    if (v) v.muted = !preview.muted;
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold">Ranked Moments</h2>
          <p className="text-muted-foreground">Review and select the clips to generate.</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setSelectedIds(new Set(candidates.map((c) => c.id)))} disabled={loading} size="sm">Select all</Button>
          <Button onClick={() => setSelectedIds(new Set())} variant="outline" size="sm" disabled={loading}>Clear</Button>
          <Button onClick={() => window.location.reload()} variant="outline" size="sm" disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      {loading && <div className="text-muted-foreground">Loading candidates…</div>}
      {titleStatus&&<p role="status">{titleStatus}</p>}

      <div className="grid gap-4">
        {candidates.map((c) => (
          <div key={c.id} className="panel p-4 hover:border-primary/50 transition border">
            <div className="flex items-start justify-between gap-3">
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold bg-primary/10 text-primary px-2 py-0.5 rounded">#{c.rank}</span>
                  <span className="text-xs font-mono text-muted-foreground">{c.start_time.toFixed(1)}s → {c.end_time.toFixed(1)}s</span>
                  <span className="ml-auto font-mono text-sm">{c.score.toFixed(0)}/100</span>
                </div>
                <div className="font-semibold">{c.title}</div>
                <p className="text-sm text-muted-foreground break-words">{c.explanation}</p>
                <div className="flex flex-wrap gap-2 my-2">{Object.entries(c.factor_scores||{}).filter(([k])=>/^[A-Z]/.test(k)).map(([k,v])=><span className="rounded bg-secondary px-2 py-1 text-xs" key={k}>{k} {v}/100</span>)}</div>
                {c.hook && <div className="text-sm"><strong>Opening</strong> “{c.hook}”</div>}
                {!!c.alternate_hooks?.length&&<details className="text-sm">
                  <summary>Alternate hooks from this clip</summary>
                  <p className="subtle my-2">Use a spoken line as the moment title. The opening stays in place.</p>
                  {[...new Set([c.hook,...c.alternate_hooks])].map(line=>line&&
                    <div key={line} className="flex flex-wrap gap-2 items-center my-2">
                      <span className="flex-1 min-w-40">{line}</span>
                      <Button variant="outline" size="sm" disabled={c.title===line} onClick={()=>useTitle(c,line)}>
                        {c.title===line?"Current title":"Use as title"}
                      </Button>
                    </div>)}
                </details>}
                {c.transcript_excerpt&&c.transcript_excerpt!==c.hook&&
                  <div className="text-sm"><strong>Ending</strong> “{c.transcript_excerpt.trim().split(/(?<=[.!?।？])\s+/).at(-1)}”</div>}
                {c.explanation?.includes("tight speaker change")&&
                  <p className="badge-warn self-start">Very short gap before the next speaker. Preview the ending.</p>}
                <div className="text-xs text-muted-foreground mt-2">{c.topic || "General"} • {c.tone || ""}</div>
              </div>
              <div className="flex items-end gap-2">
                <div className="flex flex-col gap-1">
                  <Button
                    size="sm"
                    variant={selectedIds.has(c.id) ? "default" : "outline"}
                    onClick={() => toggle(c.id)}
                  >
                    {selectedIds.has(c.id) ? "Selected" : "Select"}
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => api.updateCandidate(id!, c.id, { rejected: true })}>
                    <ThumbsDown className="w-3 h-3 mr-1" /> Reject
                  </Button>
                </div>
              </div>
            </div>
            <div className="mt-3 rounded bg-muted/20 p-3 text-xs text-muted-foreground max-h-32 overflow-y-auto">
              {c.transcript_excerpt}
            </div>
            <div className="mt-2 flex gap-1">
              <Button size="sm" variant="outline" onClick={() => api.updateCandidate(id!, c.id, { start_time: Math.max(0, c.start_time - 2), end_time: c.end_time + 2 })}>
                <Clock className="w-3 h-3" /> ±2s
              </Button>
              <Button aria-label={"Preview moment "+c.rank} size="sm" variant="ghost" onClick={() => openPreview(c)}>
                <Play className="w-3 h-3" />
              </Button>
            </div>
          </div>
        ))}
      </div>

      {selectedIds.size > 0 && (
        <div className="panel p-4 border-primary/50 bg-primary/5">
          <div className="font-semibold mb-2">{selectedIds.size} clip(s) selected</div>
          <Button onClick={() => (selectedIds.size ? navigateGenerate(id!, Array.from(selectedIds)) : null)} className="w-full">
            Generate {selectedIds.size} clip(s)
          </Button>
        </div>
      )}

      {/* candidate preview modal */}
      {preview && project?.source_path && (
        <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center p-4">
          <div className="relative z-10 bg-black rounded-xl border border-white/10 overflow-hidden w-full max-w-2xl">
            <div className="p-4 flex items-center justify-between">
              <div className="flex items-center gap-3">
                <span className="text-xs font-bold text-primary">#{preview.candidate.rank}</span>
                <span className="text-sm text-white">{preview.candidate.title}</span>
                <span className="text-xs text-muted-foreground">{preview.candidate.start_time.toFixed(1)}s → {preview.candidate.end_time.toFixed(1)}s</span>
              </div>
              <Button aria-label="Close preview" size="sm" variant="outline" onClick={closePreview}>
                <X className="w-4 h-4" />
              </Button>
            </div>
            <div className="relative bg-black w-full h-64 flex items-center justify-center">
              <video
                ref={videoRef}
                className="w-full h-full object-cover"
                src={"/api/data/projects/"+id+"/source/"+encodeURIComponent(project.source_path.replaceAll("\\","/").split("/").pop()||"")}
                onLoadedMetadata={e=>{e.currentTarget.currentTime=preview.candidate.start_time}}
                onTimeUpdate={e=>{
                  const v=e.currentTarget;
                  if(v.currentTime>=preview.candidate.end_time)v.pause();
                  setPreview({...preview,currentTime:v.currentTime,playing:!v.paused})
                }}
                controls
                autoPlay
              />
            </div>
            <div className="p-3">
              <div className="flex items-center justify-between text-xs text-muted-foreground mb-2">
                <span>{preview.currentTime.toFixed(1)}s</span>
                <span>{preview.candidate.end_time.toFixed(1)}s</span>
              </div>
              <input
                type="range"
                min={preview.candidate.start_time}
                max={preview.candidate.end_time}
                step="0.1"
                value={preview.currentTime}
                onChange={(e) => {
                  const v = videoRef.current;
                  if (v) v.currentTime = Number(e.target.value);
                  setPreview({ ...preview, currentTime: Number(e.target.value) });
                }}
                className="w-full h-1.5 accent-primary cursor-pointer -mt-0.5"
              />
              <div className="flex items-center gap-3 mt-3">
                <Button size="sm" variant="outline" onClick={() => skipPreview(-5)}>
                  <SkipBack className="w-3 h-3" /> -5s
                </Button>
                <Button size="sm" onClick={togglePreviewPlay}>
                  {preview.playing ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                </Button>
                <Button size="sm" variant="outline" onClick={() => skipPreview(5)}>
                  +5s <SkipForward className="w-3 h-3" />
                </Button>
                <Button size="sm" variant="outline" onClick={togglePreviewMute}>
                  {preview.muted ? <VolumeX className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
                </Button>
                <p className="ml-auto text-xs text-white">{preview.candidate.score.toFixed(0)}/100</p>
              </div>
            </div>
          </div>
          <div className="absolute inset-0 bg-black/80" onClick={closePreview} />
        </div>
      )}
    </div>
  );
}

function navigateGenerate(projectId: string, ids: string[]) {
  (window as any).location.href = `/projects/${projectId}/generate?cands=${ids.join(",")}`;
}
