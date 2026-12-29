import { useEffect, useState } from "react";
import MotionControls, {defaults} from "../components/MotionControls";
import EditorialPreference from "../components/EditorialPreference";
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
  const [style,setStyle]=useState("auto");
  const [preference,setPreference]=useState("balanced");
  const [count,setCount]=useState("");
  const [recutStatus,setRecutStatus]=useState("");
  const [focus,setFocus]=useState("");
  const [finish,setFinish]=useState("speaker-cut");
  const [motion,setMotion]=useState(defaults);
  const [error,setError] = useState("");
  const [cleared,setCleared]=useState<string[]>(JSON.parse(localStorage.getItem("cleared-"+id)||"[]"));
  const active = jobs.filter(j=>!["COMPLETED","FAILED","CANCELLED"].includes(j.status));
  const recent = jobs.filter((j,i)=>jobs.findIndex(k=>k.type===j.type&&k.result?.clip_id===j.result?.clip_id)===i);
  const analyzeJob = jobs.find(j => !["FAILED","COMPLETED","CANCELLED","QUEUED"].includes(j.status)) || jobs.find(j=>j.status==="QUEUED") || recent.find(j=>j.status==="FAILED") || jobs[0];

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
          const root="/api/data/projects/"+id+"/transcripts/";
          let tr=await fetch(root+"words_edited.json");
          if(!tr.ok)tr=await fetch(root+"words.json");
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

  const startTime=jobs.length?Math.min(...jobs.map(job=>Date.parse(job.created_at+"Z"))):Date.now();
  const endTime=active.length||!jobs.length?Date.now():Math.max(...jobs.map(job=>Date.parse(job.updated_at+"Z")));
  const sourceName = project?.source_url ? project.source_url : "Uploaded file";

  return (
    <div className="analysis-page space-y-6 p-6">
      <div className="flex items-center gap-2">
        <Play className="w-5 h-5 text-primary" />
        <h2 className="text-xl font-semibold">Analysis {project.name}</h2>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="panel p-4">
          <div className="text-xs text-muted-foreground mb-2">Source</div>
          {project.manifest?.thumbnail && <img className="my-2 rounded max-h-36" alt="Source thumbnail" src={"/api/data/projects/"+id+"/thumbnails/source.jpg"}/>}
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
          {active.length>0 && <Button variant="outline" onClick={async()=>{
            try {await Promise.all(active.map(j=>api.cancelJob(j.id)))}catch(e){setError(String(e))}
          }}>Cancel pending work</Button>}
          {["FAILED","CANCELLED"].includes(analyzeJob?.status) && <Button onClick={async()=>{
            const r=await fetch(`/api/jobs/${analyzeJob.id}/retry`,{method:"POST"});
            if (!r.ok) setError(await r.text());
          }}>Retry job</Button>}
          {analyzeJob && <p className="text-sm py-2">{Math.max(0,Math.round((endTime-startTime)/1000))}s elapsed {clips.length>0 && <>· {clips.filter(c=>c.status==="rendered").length}/{clips.length} rendered</>} {transcript&&" · Whisper "+transcript.device}</p>}
          <div className="mb-2">{analyzeJob ? `${analyzeJob.status} (${analyzeJob.progress}%)` : (project?.status || "—")}</div>
          <div className="w-full bg-secondary rounded-full h-2">
            <div className="bg-primary h-2 rounded-full" style={{ width: `${analyzeJob?.progress || 0}%` }} />
          </div>
          <div className="text-xs text-muted-foreground mt-1">{analyzeJob?.error || analyzeJob?.message || (analyzeJob?.error ? analyzeJob.error : "Analysis not started yet")}</div>
        </div>
      </div>

      <div className="panel p-4">
        <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-3 flex items-center gap-2">Pipeline</div>
        <div className="pipeline flex flex-wrap items-center gap-5">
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
                <div className={cls}><span className="classic-step">{s.charAt(0)}</span><span className="glass-step">{idx+1}</span></div>
                {s !== STEPS[STEPS.length - 1] && <div className="absolute -top-3 left-1/2 w-px bg-border -translate-x-1/2" />}
                <span className="text-xs text-muted-foreground">{s}</span>
              </div>
            );
          })}
        </div>
      </div>

      <details className="panel p-4">
        <summary className="cursor-pointer">Job log</summary>
        <Button variant="outline" onClick={()=>{
          const ids=jobs.filter(j=>j.status==="COMPLETED").map(j=>j.id);
          localStorage.setItem("cleared-"+id,JSON.stringify(ids));setCleared(ids)
        }}>Clear completed from view</Button>
        {jobs.filter(j=>!cleared.includes(j.id)).map(j=><div className="text-sm my-2" key={j.id}>
          {j.updated_at} UTC · {j.type} · {j.status} · {j.progress}% · {j.error||j.message}
          {["FAILED","CANCELLED"].includes(j.status)&&recent.includes(j)&&<Button onClick={async()=>{
            const r=await fetch("/api/jobs/"+j.id+"/retry",{method:"POST"});if(!r.ok)setError(await r.text())
          }}>Retry</Button>}
        </div>)}
      </details>
      {transcript && <div className="panel p-4 flex flex-wrap items-center gap-3">
        <input aria-label="Topic for local AI" className="w-full" value={focus} onChange={e=>setFocus(e.target.value)} maxLength={300} placeholder="Find moments about a topic, or leave blank for general highlights"/>
        <MotionControls value={motion} onChange={setMotion} start={moments[0]?.start_time||0}
          duration={moments[0]?.duration||6} emphasis={moments[0]?.topic||""}
          src={project.source_path?"/api/data/projects/"+id+"/source/"+encodeURIComponent(project.source_path.replaceAll("\\","/").split("/").pop()):undefined}
          words={transcript.words} captions={project.manifest?.options?.captions!==false}/>
        <select aria-label="Finish" value={finish} onChange={e=>setFinish(e.target.value)}>
          <option value="speaker-cut">Speaker cut · full frame, original audio</option>
          <option value="cinema">Cinematic · music and SFX</option>
          <option value="cinema-dry">Cinematic · original audio</option>
          <option value="editorial">Editorial · layered type and quotes</option><option value="motion">Kinetic captions</option><option value="natural">Natural</option><option value="off">Original look</option></select>
        <label>New cuts · saved transcript, automatic length, no title <select value={style} onChange={e=>setStyle(e.target.value)}>
          <option value="auto">Automatic</option><option value="podcast">Podcast · favor Q&amp;A</option><option value="impact">Punchline · 9–19s</option><option value="story">Story · 30–60s</option><option value="classic">Classic</option>
        </select></label>
        <EditorialPreference value={preference} onChange={setPreference}/>
        <label>Render <select value={count} onChange={e=>setCount(e.target.value)}>
          <option value="">Project count</option>
          <option value="1">Best moment only</option>
          <option value="3">Top 3</option>
          <option value="5">Top 5</option>
        </select></label>
        <Button disabled={active.length>0||recutStatus==="Queuing…"} onClick={async()=>{
          setRecutStatus("Queuing…");
          try {
            const params=new URLSearchParams({style,finish,preference,...motion});
            if(count)params.set("count",count);
            const response=await fetch("/api/projects/"+id+"/recut?"+params,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({focus})});
            if(!response.ok)throw Error((await response.json()).detail||"Could not queue cuts");
            setRecutStatus("Queued · existing clips are kept. Identical cuts are reused.");
          }catch(e){setRecutStatus(String(e))}
        }}>Find new moments</Button>
        <span className="text-sm">{recutStatus}</span>
      </div>}
      {moments.length>0 && <a className="underline mr-5" href={"/projects/"+id+"/candidates"}>Review ranked moments</a>}
      {clips.some(c=>c.status==="rendered") && <a className="underline" href={`/api/projects/${id}/downloads`}>Download all completed clips</a>}
      {error && <p role="alert">{error}</p>}
      <div className="grid gap-4 md:grid-cols-3">
        {[...clips].sort((a,b)=>(moments.find(m=>m.id===a.candidate_id)?.rank||0)-(moments.find(m=>m.id===b.candidate_id)?.rank||0)).map(c=>{
          const m=moments.find(x=>x.id===c.candidate_id);
          const filename=c.output_path?.split(/[/\\]/).pop();
          const src= `/api/data/projects/${id}/clips/${c.id}.mp4`;
          return <article key={c.id} className="panel p-4 space-y-3">
            <div className="text-xs uppercase tracking-wide text-muted-foreground">{c.settings?.finish==="editorial"?(m?.overlap_group?.startsWith("v3-")?"Editorial draft · ":"Editorial · "):""}{m?.overlap_group?.includes("-podcast-")?"Podcast":c.settings?.caption_style||"Classic"}</div>
            {c.settings?.finish==="speaker-cut" && <span className="text-xs text-primary">Speaker cut · original audio</span>}
            {c.settings?.finish?.startsWith("cinema") && <span className="text-xs text-primary">{c.settings.finish==="cinema"?"Cinematic · music and SFX":"Cinematic · original audio"}</span>}
            {c.settings?.look_name&&<div className="text-sm font-semibold">{c.settings.look_name} · {c.settings.graphic}</div>}
            {c.settings?.depth && <div className="text-xs text-muted-foreground">{c.settings.layout||"preset"} · {c.fps} fps · {c.settings.typeface||c.settings.depth} · {c.settings.zoom||"off"} zoom</div>}
            <h3>{c.settings?.studio?"Timeline edit · ":""}{m ? "#"+m.rank+" "+m.title : "Edited clip"}</h3>
            {m?.factor_scores?.["Audio pause"]===100 && !c.settings?.studio && c.end_time===m.end_time &&
              <p className="text-xs text-muted-foreground">Ends in a detected pause · {Math.round((m.end_time-m.start_time)*10)/10}s</p>}
            {["editorial","cinema","cinema-dry"].includes(c.settings?.finish) && m?.topic && m.topic!==m.title && m.transcript_excerpt?.includes(m.topic) && (m.explanation?.includes("question and response") || /[.!।]$/.test(m.topic)) &&
              <blockquote className="border-l-2 border-primary pl-3 font-serif italic text-lg">“{m.topic}”</blockquote>}
            <p>{c.start_time}s – {c.end_time}s · {c.status}</p>
            <p className="text-sm">{c.duration.toFixed(1)}s</p>
            <details><summary className="cursor-pointer">Transcript preview</summary>{m?.transcript_excerpt}</details>
            <p>Score {m?.score} · {m?.explanation}</p>
            {filename&&<p className="break-words text-sm text-muted-foreground" title={c.output_path}>{filename}</p>}
            {c.status==="rendered" && <><video className="w-full max-h-96" controls preload="metadata" src={src}/><a download href={src}>Download MP4</a> <a download href={`/api/data/projects/${id}/clips/${c.id}.srt`}>Subtitles</a></>}
            {c.status==="failed" && c.error && <p>{c.error} <Button onClick={()=>api.rerenderClip(c.id)}>Retry</Button></p>}
            <a className="block underline" href={`/clips/${c.id}/editor`}>{c.status==="rendered"?"Edit clip":"Edit source draft"}</a>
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
