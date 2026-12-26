import {Link} from "react-router-dom";
import {ArrowUpRight, ChevronRight, Cpu, Film, Plus, Scissors, FolderOpen, CircleCheck, Activity, Clapperboard} from "lucide-react";
import {Badge, Progress} from "../components/ui";
import type {Clip, Project, Job} from "../lib/api";

type Overview = {
  projects:Project[]; clips:Clip[]; failed:boolean
  sys:{recent_jobs:Job[];cpu?:{used_pct:number};ram?:{used_pct:number};encoder?:string;
    gpu?:{name:string}[];storage?:{projects_footprint_mb:number;disk_free_gb:number}}|null
  providers:{global_enabled:boolean}|null
}

function duration(seconds?:number|null) {
  if(seconds==null)return "—"
  const n=Math.round(seconds)
  return [Math.floor(n/3600)||null,Math.floor(n/60)%60,n%60].filter(v=>v!==null)
    .map((v,i)=>i?String(v).padStart(2,"0"):v).join(":")
}

export default function WorkspaceHome({projects,clips,sys,providers,failed}:Overview) {
  const ready=clips.filter(c=>c.status==="rendered"&&c.output_path)
  const recent=projects.flatMap(project=>{
    const clip=ready.find(c=>c.project_id===project.id)
    return clip?[{project,clip}]:[]
  }).slice(0,3)
  const jobs=sys?.recent_jobs||[]
  const active=jobs.filter(j=>!["COMPLETED","FAILED","CANCELLED"].includes(j.status))
  const stats=[
    {label:"Projects",value:projects.length,icon:FolderOpen,to:"/library"},
    {label:"Total clips",value:clips.length,icon:Film,to:"/export"},
    {label:"Ready to export",value:ready.length,icon:CircleCheck,to:"/export"},
    {label:"Active jobs",value:active.length,icon:Activity,to:"#queue"}
  ]
  return <div className="home">
    <div className="home-title"><h1>Dashboard</h1><Link className="btn-primary" to="/new"><Plus size={18}/>New project</Link></div>
    {failed&&<p role="alert">Workspace data unavailable. Retrying automatically…</p>}
    {!sys&&!failed&&<p role="status">Loading projects…</p>}
    {sys&&<>
      <div className="summary-strip surface">{stats.map(({label,value,icon:Icon,to})=>{
        const body=<><Icon size={20}/><span>{label}<strong>{value}</strong></span></>
        return to.startsWith("#")?<a key={label} href={to}>{body}</a>:<Link key={label} to={to}>{body}</Link>
      })}</div>
      {recent.length>0?<section>
        <div className="section-title"><h2>Continue editing</h2><Link to="/export">Export center <ArrowUpRight size={15}/></Link></div>
        <div className="filmstrip">{recent.map(({project:p,clip:c})=>
          <Link className="surface reel" key={c.id} to={"/clips/"+c.id+"/editor"} aria-label={"Edit clip from "+p.name}>
            <div className="still">
              <Clapperboard size={32}/>
              <video muted playsInline preload="metadata" aria-hidden="true" src={"/api/data/projects/"+p.id+"/clips/"+c.id+".mp4#t=0.6"} onError={e=>e.currentTarget.hidden=true}/>
              <span>{duration(c.duration)}</span>
            </div>
            <div className="reel-info"><div><h3>{p.name}</h3><p>{c.width} × {c.height} &nbsp; / &nbsp; {c.fps} fps</p></div><Scissors size={17}/></div>
          </Link>)}</div>
      </section>:<section className="surface box"><h2>Start with a video</h2><p>Upload footage or paste a YouTube link to create clips.</p><Link className="btn-outline" to="/new">Import video</Link></section>}
      <div className="overview">
        <section className="surface box">
          <div className="section-title"><h2>Recent projects</h2><Link to="/library">View all <ChevronRight size={15}/></Link></div>
          {!projects.length&&<p>No projects yet.</p>}
          {projects.slice(0,6).map(p=><Link className="project-row" to={"/projects/"+p.id+"/analysis"} key={p.id}>
            <Film size={17}/><div><h3>{p.name}</h3><p>{p.source_url?"YouTube":"Uploaded file"} · {duration(p.source_duration)} {p.created_at&&" · "+new Date(p.created_at).toLocaleDateString(undefined,{day:"numeric",month:"short"})}</p></div>
            <Badge tone={p.status==="analyzed"?"success":p.status==="failed"?"danger":"neutral"}>{p.status}</Badge><ChevronRight size={16}/>
          </Link>)}
        </section>
        <div className="system-stack">
          <section className="surface box"><div className="section-title"><h2>Local engine</h2><Cpu size={18}/></div>
            {[["CPU",sys.cpu?.used_pct],["Memory",sys.ram?.used_pct]].map(([label,value])=>
              <div key={label}><div className="reading">{label}<span>{value==null?"—":value+"%"}</span></div><Progress value={Number(value)||0}/></div>)}
            <div className="reading">Encoder<span title={sys.gpu?.[0]?.name}>{sys.encoder||"—"}</span></div>
            <div className="reading">Projects<span>{sys.storage?.projects_footprint_mb??"—"} MB</span></div>
            <div className="reading">Free space<span>{sys.storage?.disk_free_gb??"—"} GB</span></div>
            <Link className="reading" to="/settings/providers">AI providers<span>{providers?.global_enabled?"Cloud on":"Local"} ↗</span></Link>
          </section>
        </div>
      </div>
      <section id="queue" className="surface box"><div className="section-title"><h2>Processing queue</h2><Badge>{active.length?"Active":"Idle"}</Badge></div>
        {!jobs.length&&<p>No recent activity</p>}
        {[...active,...jobs.filter(j=>!active.includes(j)).slice(0,4)].map(j=><div key={j.id} className="job-line">
          <div className="reading">{j.type} · {j.message||j.status}<span>{j.progress}%</span></div><Progress value={j.progress}/>
        </div>)}
      </section>
    </>}
  </div>
}
