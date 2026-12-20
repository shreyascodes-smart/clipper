import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { FileText, Play } from "lucide-react";

const STEPS = ["INGEST", "TRANSCRIBING", "ANALYZING", "RANKING", "RENDERING", "COMPLETED"];

export default function AnalysisPage() {
  const { id } = useParams();
  const [project, setProject] = useState<any>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [transcript, setTranscript] = useState<any>(null);
  const [clips,setClips] = useState<any[]>([]);
  const [moments,setMoments] = useState<any[]>([]);
  const [error,setError] = useState("");
  const analyzeJob = jobs.find(j => !["FAILED","COMPLETED","CANCELLED","QUEUED"].includes(j.status)) || jobs.find(j=>j.status==="QUEUED") || jobs.find(j=>j.status==="FAILED") || jobs[0];

  useEffect(() => {
    let loaded=false;
    let stopped=false;
    let t: any;
    const load = async () => {
      try {
        const p = await api.getProject(id!);
        setProject(p);
        const js = await api.listJobs(id!);
        setJobs(js);
        setClips(await api.listClips(id!));
        setMoments(await api.listCandidates(id!));
        setError("");
        const analyze = js.find((j) => j.type === "ANALYZE");
        if (!loaded && p?.source_path && analyze?.status === "COMPLETED") {
          const tr = await fetch(`/api/data/projects/${id}/transcripts/words.json`);
          if (tr.ok) {setTranscript(await tr.json()); loaded=true;}
        }
      } catch (e) {
        setError(String(e));
      }
      if (!stopped) t = setTimeout(load, 3000);
    };
    load();
    return () => { stopped=true; clearTimeout(t); };
  }, [id]);

  if (!project) return <div className="text-muted-foreground">{error || "Loading..."}</div>;

  const sourceName = project?.source_url ? project.source_url : "Uploaded file";

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2">
        <Play className="w-5 h-5 text-primary" />
        <h2 className="text-xl font-semibold">Analysis {project.name}</h2>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="panel p-4">
          <div className="text-xs text-muted-foreground mb-2">Source</div>
          <div className="text-sm">{sourceName}</div>
          {project.manifest?.size_bytes && <p>{(project.manifest.size_bytes/1048576).toFixed(1)} MB · Audio {project.manifest.audio_codec || "absent"}</p>}
          {project.source_duration != null && (
            <div className="text-xs text-muted-foreground mt-1">
              {project.source_duration.toFixed(1)}s - {project.source_width}x{project.source_height} @ {project.source_fps?.toFixed(1)} fps
            </div>
          )}
        </div>
        <div className="panel p-4 flex flex-col">
          <div className="text-xs text-muted-foreground mb-2">Current job</div>
          {analyzeJob?.status==="FAILED" && <Button onClick={async()=>{
            const r=await fetch(`/api/jobs/${analyzeJob.id}/retry`,{method:"POST"});
            if (!r.ok) setError(await r.text());
          }}>Retry job</Button>}
          <div className="mb-2">{analyzeJob ? `${analyzeJob.status} (${analyzeJob.progress}%)` : (project?.status || "—")}</div>
          <div className="w-full bg-secondary rounded-full h-2">
            <div className="bg-primary h-2 rounded-full" style={{ width: `${analyzeJob?.progress || 0}%` }} />
          </div>
          <div className="text-xs text-muted-foreground mt-1">{analyzeJob?.error || analyzeJob?.message || (analyzeJob?.error ? analyzeJob.error : "Analysis not started yet")}</div>
        </div>
      </div>

      <div className="panel p-4">
        <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-3 flex items-center gap-2">Pipeline</div>
        <div className="flex items-center gap-2">
          {STEPS.map((s, idx) => {
            // activeStep reflects the current ANALYZE job status; fall back to INGEST status if
            // analysis hasn't started yet. Nothing is "done" until it has actually run.
            const currentStatus = analyzeJob?.status==="QUEUED" ? (analyzeJob.type==="RENDER_CLIP"?"RANKING":"INGEST") : analyzeJob?.status==="DOWNLOADING"?"INGEST":analyzeJob?.status;
            const order = STEPS;
            const currentRank = order.indexOf(currentStatus);
            const done = idx <= currentRank;
            const base = "w-8 h-8 rounded-full border flex items-center justify-center text-xs z-10";
            const cls = done ? base + " bg-primary text-primary-foreground border-primary" : base + " bg-card border-border";
            return (
              <div key={s} className="flex flex-col items-center gap-1 relative">
                <div className={cls}>{s.charAt(0)}</div>
                {s !== STEPS[STEPS.length - 1] && <div className="absolute -top-3 left-1/2 w-px bg-border -translate-x-1/2" />}
                <span className="text-xs text-muted-foreground">{s}</span>
              </div>
            );
          })}
        </div>
      </div>

      {clips.some(c=>c.status==="rendered") && <a className="underline" href={`/api/projects/${id}/downloads`}>Download all completed clips</a>}
      {error && <p role="alert">{error}</p>}
      <div className="grid gap-4 md:grid-cols-3">
        {clips.map(c=>{
          const m=moments.find(x=>x.id===c.candidate_id);
          const src= `/api/data/projects/${id}/clips/${c.id}.mp4`;
          return <article key={c.id} className="panel p-4 space-y-3">
            <h3>#{m?.rank} {m?.title}</h3>
            <p>{c.start_time}s – {c.end_time}s · {c.status}</p>
            <p>Score {m?.score} · {m?.explanation}</p>
            {c.status==="rendered" && <><video className="w-full max-h-96" controls preload="metadata" src={src}/><a download href={src}>Download MP4</a> <a download href={`/api/data/projects/${id}/clips/${c.id}.srt`}>Subtitles</a></>}
            {c.error && <p>{c.error} <Button onClick={()=>api.rerenderClip(c.id)}>Retry</Button></p>}
            <a className="block underline" href={`/clips/${c.id}/editor`}>Edit clip</a>
          </article>
        })}
      </div>
      {transcript && (
        <div className="panel p-4">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4" />
              <span className="font-semibold">Transcript ({transcript.word_count} words, {transcript.language})</span>
            </div>
          </div>
          <div className="h-96 overflow-y-auto text-sm font-mono text-muted-foreground space-y-1">
            {transcript.segments.map((s: any) => (
              <div key={s.id} className="whitespace-pre-wrap">
                [{s.start.toFixed(1)}s - {s.end.toFixed(1)}s] {s.text}
              </div>
            ))}
          </div>
        </div>
      )}

      {!transcript && analyzeJob?.status === "COMPLETED" && (
        <Button onClick={() => window.location.reload()}>Refresh</Button>
      )}
    </div>
  );
}
