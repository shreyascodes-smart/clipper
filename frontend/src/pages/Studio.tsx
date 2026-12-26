import {useEffect,useRef,useState, type PointerEvent as PE} from "react";
import {Link,useParams} from "react-router-dom";
import {ArrowLeft,Undo2,Redo2,Play,Pause,Scissors,Trash2,Plus,Copy,Download,SkipBack,ChevronLeft,ChevronRight,Upload,Type,Layers,Volume2} from "lucide-react";
import {api,type Clip} from "../lib/api";
import {type Media,camera,active,assemble,clamp,clock,duration,lengthOf,offset,split,trim,type Edit,type Layer,type Scene} from "./timeline";
import "./studio.css";

type Font={id:string;name:string}
type Data={url:string;peaks:number[];edit:Edit;original:Edit;fonts:Font[];draft:boolean}
const builtins=[{id:"book",name:"Baskerville Old Face"},{id:"classic",name:"Garamond"},{id:"modern",name:"Gill Sans MT"}]
builtins.push(...Object.entries({condensed:"Impact",franklin:"Franklin Gothic Demi Cond",bodoni:"Bodoni MT",heavy:"Arial Black",grotesk:"Bahnschrift",italic:"Georgia",hindi:"Nirmala UI"}).map(([id,name])=>({id,name})))
async function request(url:string,opts?:RequestInit){
  const r=await fetch(url,opts)
  if(!r.ok)throw Error((await r.text()).slice(0,240))
  return r.json()
}
async function register(project:string,f:Font){
  const font=new FontFace("Studio"+f.id,"url(/api/data/projects/"+project+"/fonts/"+f.id+".ttf)")
  document.fonts.add(await font.load())
}
export default function Studio(){
  const {id}=useParams()
  const [data,set]=useState<{clip:Clip;data:Data}>()
  const [error,fail]=useState("")
  useEffect(()=>{
    let live=true
    Promise.all([api.getClip(id!),request("/api/clips/"+id+"/studio"+window.location.search)]).then(async([clip,data])=>{
      if(new URLSearchParams(window.location.search).get("layers")==="true"&&!data.edit.separated){
        throw Error("Layer separation is unavailable. Restart Clippers with the latest backend, then reopen the generated cut.")
      }
      await Promise.allSettled(data.fonts.map((f:Font)=>register(clip.project_id,f)))
      if(live)set({clip,data})
    }).catch(e=>fail(String(e)))
    return ()=>{live=false}
  },[id])
  return data?<Workspace key={id} {...data}/>:<div className="studio loading">{error||"Preparing timeline preview and audio waveform…"}<Link to="/">Back to projects</Link></div>
}

function MediaPreview({m,time,playing,url,volume}:{m:Media;time:number;playing:boolean;url:string;volume:number}){
  const ref=useRef<HTMLVideoElement>(null)
  const visible=time>=m.a&&time<m.b
  useEffect(()=>{
    const player=ref.current
    if(!player)return
    player.volume=volume
    if(!visible){player.pause();return}
    const pos=m.skip+time-m.a
    if(!playing||Math.abs(player.currentTime-pos)>.12)player.currentTime=pos
    if(!playing)player.pause()
    else if(player.paused)void player.play().catch(()=>{})
  },[time,volume,playing,visible,m])
  return m.kind==="image"?<img draggable={false} src={url}/>:<video playsInline ref={ref} src={url} preload="auto"/>
}

type Spoken={word:string;start:number;end:number}
function GeneratedControls({clip,onSeek}:{clip:Clip;onSeek:(t:number)=>void}){
  const [words,setWords]=useState<Spoken[]>([])
  const [status,statusText]=useState("")
  const [busy,setBusy]=useState(false)
  const [next,setNext]=useState("")
  const [settings,update]=useState<any>(clip.settings||{})
  useEffect(()=>{
    let live=true
    async function load(){
      const root="/api/data/projects/"+clip.project_id+"/transcripts/"
      const source=settings.edited_words??(await request(root+"words_edited.json").catch(()=>request(root+"words.json"))).words
      if(live)setWords(source.filter((w:Spoken)=>w.end>clip.start_time&&w.start<clip.end_time))
    }
    load().catch(()=>statusText("Transcript unavailable"))
    return ()=>{live=false}
  },[clip.id])
  useEffect(()=>{
    if(!next)return
    const timer=setInterval(async()=>{
      try{
        const c=await api.getClip(next)
        if(c.status==="rendered"||c.status==="failed"||c.status==="cancelled"){
          clearInterval(timer);setBusy(false)
          statusText(c.status==="rendered"?"Ready":c.error||c.status)
        }
      }catch{clearInterval(timer);setBusy(false);statusText("Check the project for your version.")}
    },2500)
    return ()=>clearInterval(timer)
  },[next])
  async function revise(){
    setBusy(true);statusText("Rendering…")
    try{
      const result=await api.createClip({project_id:clip.project_id,candidate_id:clip.candidate_id,
        start_time:clip.start_time,end_time:clip.end_time,width:clip.width,height:clip.height,fps:clip.fps,
        settings:{...settings,edited_words:words}})
      setNext(result.clip_id)
    }catch(e){setBusy(false);statusText(String(e))}
  }
  return <details className="generated-tools" open>
    <summary>Generated captions &amp; motion</summary>
    <p>Revise the base video before adding layers. A new copy keeps the current draft intact.</p>
    <label>Camera<select value={settings.zoom||"off"} onChange={e=>update({...settings,zoom:e.target.value})}>
      {["off","soft","punch","glide","drift"].map(k=><option key={k}>{k}</option>)}</select></label>
    <label>Behind speaker<select value={settings.depth||"off"} onChange={e=>update({...settings,depth:e.target.value})}>
      {["off","serif","outline","bold"].map(k=><option key={k}>{k}</option>)}</select></label>
    <label><input type="checkbox" checked={settings.burn_captions!==false} onChange={e=>update({...settings,burn_captions:e.target.checked})}/> Render captions</label>
    <div className="spoken">{words.map((w,i)=><input key={i} aria-label={"Word "+(i+1)} value={w.word.trimStart()}
      style={{width:Math.max(4,w.word.length+2)+"ch"}} onFocus={()=>onSeek(w.start-clip.start_time)}
      onChange={e=>setWords(words.map((a,n)=>n===i?{...a,word:e.target.value}:a))}/>)}</div>
    <button disabled={busy||!words.length} onClick={revise}>Render revised base</button>
    {status==="Ready"?<a href={"/clips/"+next+"/editor"}>Open revised timeline ↗</a>:<small>{status}</small>}
  </details>
}

function Workspace({clip,data}:{clip:Clip;data:Data}){
  const [d,set]=useState<Edit>(data.edit), [fonts,setFonts]=useState(data.fonts)
  const [time,tick]=useState(0),[playing,play]=useState(false),[index,select]=useState(data.edit.layers.length?0:-1)
  const [scene,pick]=useState(0),[scale,zoom]=useState(1),[status,note]=useState(data.draft?"Draft restored":"Ready")
  const [message,notify]=useState(""),[busy,lock]=useState(false),[version,output]=useState("")
  const [template,saveTemplate]=useState(localStorage.getItem("studio-style")||"")
  const video=useRef<HTMLVideoElement>(null),stage=useRef<HTMLDivElement>(null),track=useRef<HTMLDivElement>(null)
  const past=useRef<Edit[]>([]),future=useRef<Edit[]>([]),running=useRef(0),queue=useRef(Promise.resolve()),previous=useRef(data.edit)
  const scenes=d.scenes,total=duration(scenes),selected=d.layers[index],shot=scenes[scene]||scenes[0]
  const now=Math.max(0,active(scenes,Math.min(total-.001,time))),s=scenes[now]
  const pct=(t:number)=>100*t/total+"%"
  const base="/api/clips/"+clip.id
  const [mediaIndex,choose]=useState(-1)
  const [resolution,res]=useState(Math.min(clip.width,clip.height))
  const ratio=resolution/Math.min(clip.width,clip.height)
  const width=Math.round(clip.width*ratio/2)*2,height=Math.round(clip.height*ratio/2)*2
  const media=d.media[mediaIndex]
  const solo=d.sourceSolo||d.media.some(m=>m.audio&&m.solo)
  const sourceLevel=d.sourceMute||(solo&&!d.sourceSolo)?0:d.sourceGain*d.master
  const latest=useRef(d)
  latest.current=d
  const level=useRef(sourceLevel)
  level.current=sourceLevel
  const [motion,storeMotion]=useState(localStorage.getItem("studio-camera")||"")
  function mix(next:Edit){
    remember();set(next);if(!busy)output("")
  }
  const row=(i:number,patch:Partial<Media>,moving=false)=>{
    const next={...d,media:d.media.map((m,j)=>i===j?{...m,...patch}:m)}
    if(moving)mount(next);else if(Object.keys(patch).every(k=>["mute","solo","gain","fade"].includes(k)))mix(next);else commit(next)
  }
  async function importMedia(file:File){
    const fd=new FormData();fd.append("file",file)
    lock(true);play(false);notify("Importing layer…")
    try{
      const asset=await request(base+"/media",{method:"POST",body:fd})
      const doc=latest.current
      const end=duration(doc.scenes),a=Math.min(time,end-.1)
      const item:Media={...asset,a,b:Math.min(end,a+asset.length),x:50,y:50,size:60,opacity:1,gain:.6,skip:0,fade:0,solo:false,mute:false,hidden:false}
      past.current=[...past.current.slice(-59),doc];future.current=[];mount({...doc,media:[...doc.media,item]});choose(doc.media.length);select(-1);seek(a,doc);output("");notify("")
    }catch(e){notify(String(e))}finally{lock(false)}
  }
  const face=(key:string)=>builtins.find(f=>f.id===key)?.name||"Studio"+key
  const mount=(next:Edit)=>{
    set(next);play(false);if(!busy)output("");tick(t=>Math.min(t,duration(next.scenes)))
    select(n=>n>=next.layers.length?-1:n);pick(n=>Math.min(next.scenes.length-1,n))
  }
  function remember(){past.current=[...past.current.slice(-59),d];future.current=[]}
  function commit(next:Edit){if(next!==d){remember();mount(next)}}
  function history(back:boolean){clearMedia()
    const a=back?past:future,b=back?future:past,doc=a.current.pop()
    if(doc){b.current.push(d);mount(doc);select(-1)}
  }
  function save(doc:Edit){
    const write=queue.current.then(()=>request(base+"/studio",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(doc)}))
    queue.current=write.then(()=>note("Saved")).catch(e=>{note("Save failed");notify(String(e))})
    return write
  }
  useEffect(()=>{
    if(previous.current===d)return
    previous.current=d
    note("Saving…")
    const h=setTimeout(()=>{void save(d).catch(()=>{/* save already displays the failure */})},450)
    return ()=>clearTimeout(h)
  },[d])
  useEffect(()=>{
    if(!version)return
    let live=true
    const h=setInterval(async()=>{
      try{
        const c=await api.getClip(version)
        if(!live)return
        if(c.status==="rendered"){notify("Export ready");lock(false);clearInterval(h)}
        if(["failed","cancelled"].includes(c.status)){notify(c.error||c.status);lock(false);clearInterval(h);output("")}
      }catch{notify("Checking export…")}
    },1600)
    return ()=>{live=false;clearInterval(h)}
  },[version])
  async function render(){
    if(busy)return
    lock(true);play(false);notify("Exporting a new version…")
    try{
      await save(d)
      const result=await api.createClip({project_id:clip.project_id,candidate_id:clip.candidate_id,
        start_time:clip.start_time,end_time:clip.end_time,width,height,
        fps:clip.fps,settings:{studio:d,caption_style:"Timeline",finish:"timeline"}})
      output(result.clip_id)
    }catch(e){notify(String(e));lock(false)}
  }
  function seek(t:number,doc=d){
    const end=duration(doc.scenes),v=video.current
    t=clamp(t,0,end)
    const n=Math.max(0,active(doc.scenes,Math.min(t,end-.001)))
    running.current=n;tick(t)
    if(v&&v.readyState>=1){v.currentTime=doc.scenes[n].a+t-offset(doc.scenes,n);v.volume=doc.scenes[n].gain*level.current}
  }
  useEffect(()=>{if(!playing)seek(time)},[d])
  useEffect(()=>{
    const v=video.current
    if(!v)return
    if(!playing){v.pause();return}
    seek(time>=total-.01?0:time)
    let frame=0
    function loop(){
      if(!v)return
      const n=running.current,part=scenes[n]
      if(!v.seeking){
        if(v.currentTime>=part.b-.014||v.ended){
          if(n+1===scenes.length){play(false);tick(total);return}
          seek(offset(scenes,n+1));void v.play()
        }else tick(offset(scenes,n)+Math.max(0,v.currentTime-part.a))
      }
      frame=requestAnimationFrame(loop)
    }
    v.play().then(()=>{frame=requestAnimationFrame(loop)}).catch(()=>play(false))
    return ()=>{cancelAnimationFrame(frame);v.pause()}
  },[playing,scenes])
  useEffect(()=>{if(video.current)video.current.volume=s.gain*sourceLevel},[s,sourceLevel])
  function layer(i:number,patch:Partial<Layer>,drag=false){
    const next={...d,layers:d.layers.map((l,k)=>k===i?{...l,...patch}:l)}
    if(drag)mount(next);else commit(next)
  }
  function change(patch:Partial<Scene>){commit({...d,scenes:scenes.map((x,i)=>i===scene?{...x,...patch}:x)})}
  function add(kind:Layer["kind"]){clearMedia()
    const a=Math.min(time,total-.1)
    const row:Layer={kind,a,b:Math.min(total,a+2.5),text:kind==="title"?"New title":"New caption",x:50,y:kind==="title"?33:60,
      size:kind==="title"?9:5.5,color:"#fffaf1",font:"book",animation:"fade"}
    commit({...d,layers:[...d.layers,row]});select(d.layers.length);seek(a)
  }
  function cut(){clearMedia()
    const next=split(d,time)
    if(next!==d){commit(next);pick(active(next.scenes,time));select(-1)}
  }
  function join(){
    const next=scenes[scene+1]
    if(!next||Math.abs(next.a-shot.b)>.001)return
    const items=scenes.slice()
    if(shot.keys.length+next.keys.length>=32){notify("Maximum 32 camera keys per shot");return}
    items.splice(scene,2,{...shot,b:next.b,endZoom:next.endZoom,keys:[...shot.keys,{t:shot.b,z:shot.endZoom},...next.keys]})
    commit({...d,scenes:items})
  }
  function arrange(op:number){
    const order=scenes.map((scene,index)=>({scene,index}))
    let to=scene
    if(op===0&&scenes.length>1){order.splice(scene,1);to=Math.min(scene,order.length-1)}
    else if(op===2&&order.length<64){order.splice(scene,0,order[scene]);to++}
    else if(Math.abs(op)===1&&order[scene+op]){to+=op;order.splice(to,0,order.splice(scene,1)[0])}
    else return
    const next=assemble(d,order);commit(next);pick(to);select(-1);seek(offset(next.scenes,to),next)
  }
  function remove(){if(media){commit({...d,media:d.media.filter((_,i)=>i!==mediaIndex)});choose(-1)}else if(selected){commit({...d,layers:d.layers.filter((_,k)=>k!==index)});select(-1)}else arrange(0)}
  useEffect(()=>{
    function keys(e:KeyboardEvent){
      if((e.target as HTMLElement).closest("input,textarea,select,[contenteditable]"))return
      if(e.ctrlKey||e.metaKey){
        if(e.key==="z"||e.key==="y"){e.preventDefault();history(e.key==="z"&&!e.shiftKey)}
        if(e.key==="s"){e.preventDefault();void save(d)}
      }else if(e.code==="Space"){e.preventDefault();play(p=>!p)}
      else if(e.key==="s")cut()
      else if(e.key==="Delete")remove()
      else if(e.key==="ArrowLeft"||e.key==="ArrowRight"){play(false);seek(time+(e.key==="ArrowLeft"?-1:1)/clip.fps)}
    }
    window.addEventListener("keydown",keys)
    return ()=>window.removeEventListener("keydown",keys)
  })
  function drag(e:PE,fn:(x:number,y:number)=>void){
    e.preventDefault();e.stopPropagation();play(false)
    const x=e.clientX,y=e.clientY
    let moved=false
    function move(p:PointerEvent){
      if(!moved&&Math.hypot(p.clientX-x,p.clientY-y)<3)return
      if(!moved){remember();moved=true}
      fn(p.clientX-x,p.clientY-y)
    }
    function done(){window.removeEventListener("pointermove",move);window.removeEventListener("pointerup",done);window.removeEventListener("pointercancel",done)}
    window.addEventListener("pointermove",move);window.addEventListener("pointerup",done);window.addEventListener("pointercancel",done)
  }
  function moveText(e:PE,i:number,edge?:"a"|"b"){
    const l=d.layers[i],width=track.current!.clientWidth
    clearMedia();select(i);seek(l.a+Math.min(.15,(l.b-l.a)/2))
    drag(e,dx=>{
      const dt=dx/width*total,min=Math.min(.08,l.b-l.a)
      const a=clamp(l.a+dt,0,total-(l.b-l.a))
      layer(i,edge==="a"?{a:clamp(l.a+dt,0,l.b-min)}:edge==="b"?{b:clamp(l.b+dt,l.a+min,total)}:{a,b:a+(l.b-l.a)},true)
    })
  }
  async function upload(file:File){
    try{
      const fd=new FormData();fd.append("file",file)
      const f=await request(base+"/fonts",{method:"POST",body:fd})
      await register(clip.project_id,f)
      setFonts(prev=>[...prev.filter(x=>x.id!==f.id),f]);if(selected)layer(index,{font:f.id})
      notify(f.name+" added to project")
    }catch(e){notify(String(e))}
  }
  const textStyle=selected&&{font:selected.font,size:selected.size,color:selected.color,x:selected.x,y:selected.y,animation:selected.animation}
  const progress=clamp((time-offset(scenes,now))/lengthOf(s),0,1)
  const zoomValue=camera(s,s.a+progress*lengthOf(s))
  const keyTime=shot.a+time-offset(scenes,scene)
  const atKey=shot.keys.findIndex(k=>Math.abs(k.t-keyTime)<.5/clip.fps)
  const clearMedia=()=>choose(-1)
  const volume=(label:string,v:number,fn:(v:number)=>void)=><label>{label} · {Math.round(v*100)}%<input type="range" min="0" max="1" step=".01" value={v} onChange={e=>fn(+e.target.value)}/></label>
  const maxPeak=Math.max(.01,...data.peaks)
  const activeText=d.layers.map((l,i)=>({l,i})).filter(({l})=>time>=l.a&&time<l.b)
  const previewStyle={aspectRatio:clip.width+"/"+clip.height,width:"min(100%, calc(var(--preview-h) * "+clip.width/clip.height+"))"}
  const labels=["VIDEO","AUDIO","CAPTIONS","TITLES",...d.media.map((m,i)=>(m.kind==="audio"?"A":"V")+(i+2))]
  return <div className="studio">
    <header><Link to={"/projects/"+clip.project_id+"/analysis"} onClick={()=>void save(d)}><ArrowLeft size={17}/> Project</Link>
      <strong>Timeline</strong>
      {!clip.settings?.studio&&<><a href={"/clips/"+clip.id+"/editor"+(d.generated?"?raw=true":"")} onClick={()=>void save(d)}>{d.generated?"Open source draft":"Open generated cut"}</a>
      <Link to={"/clips/"+clip.id+"/editor/automatic"} onClick={()=>void save(d)}>Edit generated captions &amp; effects</Link></>}<small>{status}</small><span className="fill"/>
      <button title="Undo · Ctrl Z" onClick={()=>history(true)}><Undo2/></button>
      <button title="Redo · Ctrl Y" onClick={()=>history(false)}><Redo2/></button>
      <button onClick={()=>void save(d)}>Save</button>
      <select aria-label="Export resolution" value={resolution} onChange={e=>res(+e.target.value)}>{[...new Set([720,1080,1440,Math.min(clip.width,clip.height)])].map(r=><option key={r} value={r}>{r}p</option>)}</select>
      <button aria-pressed={d.fast} onClick={()=>commit({...d,fast:!d.fast})}>{d.fast?"Fast encode":"Quality encode"}</button>
      <button className="primary" disabled={busy} onClick={render}><Download/> {busy?"Rendering…":"Export copy"}</button>
    </header>
    {message&&<div role="status" className="notice">{message} {version&&!busy&&<a href={"/api/data/projects/"+clip.project_id+"/clips/"+version+".mp4"} target="_blank" rel="noreferrer">Open MP4 ↗</a>}<button onClick={()=>notify("")}>×</button></div>}
    <div className="workgrid">
      <aside className="script">
        {d.generated&&!clip.settings?.studio&&<div className="generated-tools">
          <a href={"/clips/"+clip.id+"/editor"+(d.separated?"":"?layers=true")} onClick={async e=>{
            e.preventDefault()
            const target=e.currentTarget.href
            try{await save(d);window.location.assign(target)}catch{notify("Could not save this draft. Please try again.")}
          }}>
            {d.separated?"View original generated cut":"Separate captions & motion ↗"}</a>
          <p>{d.separated?"Select captions or graphics on their tracks. Select the scene for camera keys.":"Creates a separate draft and caches one clean video on first use. Your original stays available."} Depth words become foreground titles. Masks and animated lettering may look different.</p>
        </div>}
        {d.generated&&!d.separated&&!clip.settings?.studio&&<GeneratedControls clip={clip} onSeek={t=>{
          const i=scenes.findIndex(x=>x.a<=t&&x.b>t)
          if(i>=0){play(false);seek(offset(scenes,i)+t-scenes[i].a)}
        }}/>}
        {d.separated&&<details><summary>Graphics &amp; titles ({d.layers.filter(l=>l.kind==="title").length})</summary>
          {d.layers.map((l,i)=>l.kind==="title"&&<button key={i} className={"phrase "+(i===index?"chosen":"")} onClick={()=>{play(false);clearMedia();select(i);seek((l.a+l.b)/2)}}>
            <small>{clock(l.a)}</small>{l.text} · {l.animation}
          </button>)}</details>}
        <div className="row"><strong>{d.generated&&!d.separated?"Extra captions":"Transcript"}</strong><span className="fill"/><button onClick={()=>add("caption")} title="New caption"><Plus/></button></div>
        {d.layers.map((l,i)=>({l,i})).filter(({l})=>l.kind==="caption").sort((a,b)=>a.l.a-b.l.a).map(({l,i})=>
          <button key={i} className={"phrase "+(i===index?"chosen":l.a<=time&&time<l.b?"active":"")} onClick={()=>{play(false);clearMedia();select(i);seek((l.a+l.b)/2)}}>
            <small>{clock(l.a).slice(0,5)}</small>{l.text||"Empty caption"}
          </button>)}
        <p>{d.generated&&!d.separated?"This preview includes the original effects.":"Choose a phrase to edit it. Drag its edges on the timeline to change its timing."}</p>
        {!clip.settings?.studio&&<Link to={"/clips/"+clip.id+"/editor/automatic"}>Automatic effects &amp; narration ↗</Link>}
      </aside>
      <main>
        <div className="monitor">
          <div ref={stage} className="stage" style={previewStyle} onPointerDown={()=>{clearMedia();select(-1);pick(now)}}>
            <div className="picture" style={{height:d.framing==="inset"?Math.min(100,84.4*clip.width/clip.height)+"%":"100%"}}>
              <video ref={video} src={data.url} playsInline preload="auto" onLoadedMetadata={()=>seek(time)}
                style={{objectFit:d.framing==="fit"?"contain":"cover",transform:"scale("+zoomValue+")"}}/>
            </div>
            {d.media.map((m,i)=>{
              const fadeTime=Math.min(m.fade,(m.b-m.a)/2)
              const gain=m.mute||(solo&&!m.solo)?0:d.master*m.gain*(fadeTime?clamp(Math.min(time-m.a,m.b-time)/fadeTime,0,1):1)
              return <div key={m.file+i} className={"media-preview "+(mediaIndex===i?"focused":"")}
                style={{display:m.hidden||time<m.a||time>=m.b||m.kind==="audio"?"none":"block",left:m.x+"%",top:m.y+"%",width:m.size+"%",opacity:m.opacity}}
                onPointerDown={e=>{select(-1);choose(i);const r=stage.current!.getBoundingClientRect()
                  drag(e,(x,y)=>row(i,{x:clamp(m.x+100*x/r.width,0,100),y:clamp(m.y+100*y/r.height,0,100)},true))}}>
                <MediaPreview m={m} playing={playing} time={time} volume={gain} url={"/api/data/projects/"+clip.project_id+"/media/"+m.file}/>
              </div>
            })}
            {activeText.map(({l,i})=>{
              const fade=l.animation==="none"?1:clamp(Math.min(time-l.a,l.b-time)/.08,0,1)
              return <div key={i} className={"overlay "+(i===index&&!playing?"selected":"")} style={{
                left:l.x+"%",top:(l.y+(l.animation==="rise"?2*clamp(1-(time-l.a)/.18,0,1):0))+"%",fontSize:l.size+"cqw",
                fontFamily:face(l.font),color:l.color,opacity:playing?fade:1,zIndex:l.kind==="title"?3:2,
                transform:"translate(-50%,-50%)"+(l.animation==="wipe"?" scaleX("+clamp((time-l.a)/.23,.01,1)+")":l.animation==="snap"?" scale("+(.88+.12*clamp((time-l.a)/.14,0,1))+")":"")
              }} onPointerDown={e=>{
                clearMedia();select(i);const rect=stage.current!.getBoundingClientRect()
                const snap=(v:number)=>Math.abs(v-50)<1?50:clamp(v,1,99)
                drag(e,(dx,dy)=>layer(i,{x:snap(l.x+dx*100/rect.width),y:snap(l.y+dy*100/rect.height)},true))
              }}>{l.text||"Type here"}</div>
            })}
          </div>
        </div>
        <div className="transport"><button onClick={()=>{play(false);seek(0)}} title="Start"><SkipBack/></button>
        <button className="primary" aria-label={playing?"Pause":"Play"} onClick={()=>play(!playing)}>{playing?<Pause/>:<Play/>}</button>
        <span>{clock(time)} / {clock(total)}</span><small>{width} × {height} · {clip.fps} fps</small></div>
      </main>
      <aside className="inspector" key={media?.file||"edit"}>
        <div className="row"><label className="upload"><Upload/> Add media<input hidden type="file" disabled={busy||d.media.length>=16} accept=".mp4,.webm,.jpg,.jpeg,.png,.wav,.mp3,.m4a" onChange={e=>{const file=e.target.files?.[0];if(file)void importMedia(file);e.target.value=""}}/></label>
          <button onClick={()=>{clearMedia();select(-1);pick(now)}}>Camera</button></div>
        <details className="mixer"><summary>Audio mixer · {1+d.media.filter(m=>m.audio).length} tracks</summary>
          {volume("Master",d.master,v=>mix({...d,master:v}))}
          {volume("Original",d.sourceGain,v=>mix({...d,sourceGain:v}))}
          <div className="row"><button aria-pressed={d.sourceMute} onClick={()=>mix({...d,sourceMute:!d.sourceMute})}>Mute</button><button aria-pressed={d.sourceSolo} onClick={()=>mix({...d,sourceSolo:!d.sourceSolo})}>Solo</button></div>
          {d.media.map((m,i)=>m.audio&&<div key={i}>{volume(m.name,m.gain,gain=>row(i,{gain}))}
            <div className="row"><button aria-pressed={m.mute} onClick={()=>row(i,{mute:!m.mute})}>Mute</button><button aria-pressed={m.solo} onClick={()=>row(i,{solo:!m.solo})}>Solo</button></div>
            <label>Fade in/out · {m.fade}s<input type="range" min="0" max={Math.min(10,(m.b-m.a)/2)} step=".05" value={m.fade} onChange={e=>row(i,{fade:+e.target.value})}/></label></div>)}
        </details>
        {media?<><strong>{media.name}</strong><small>{clock(media.a)} – {clock(media.b)}</small>
          {media.kind!=="audio"&&<>
            <label>Width · {media.size}%<input type="range" min="5" max="150" value={media.size} onChange={e=>row(mediaIndex,{size:+e.target.value})}/></label>
            {volume("Opacity",media.opacity,opacity=>row(mediaIndex,{opacity}))}
            <button onClick={()=>row(mediaIndex,{hidden:!media.hidden})}>{media.hidden?"Show":"Hide"} picture</button>
            <button onClick={()=>{commit({...d,media:[...d.media.filter((_,i)=>i!==mediaIndex),media]});choose(d.media.length-1)}}>Bring to front</button></>}
          <p>Drag the block to move it or its ends to trim. Drag the picture on the monitor to position it.</p>
          <button onClick={remove}>Remove layer</button></>:<>
        <div className="row"><strong>{selected?selected.kind==="title"?"Title":"Caption":"Scene "+(scene+1)}</strong><span className="fill"/>
          <button title="New title" onClick={()=>add("title")}><Type/> Title</button></div>
        {selected?<><textarea aria-label="Edit text" maxLength={240} value={selected.text} rows={2} onChange={e=>layer(index,{text:e.target.value})}/>
          <label>Typeface<select value={selected.font} onChange={e=>layer(index,{font:e.target.value})}>{[...builtins,...fonts].map(f=><option key={f.id} value={f.id}>{f.name}</option>)}</select></label>
          <label className="upload"><Upload/> Import TTF or OTF<input hidden type="file" accept=".ttf,.otf" onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.target.value=""}}/></label>
          <label>Size · {selected.size.toFixed(1)}%<input type="range" min="1" max="22" step=".1" value={selected.size} onChange={e=>layer(index,{size:+e.target.value})}/></label>
          <div className="row"><input aria-label="Text color" type="color" value={selected.color} onChange={e=>layer(index,{color:e.target.value})}/>
            <button onClick={()=>layer(index,{x:50,y:50})}>Center</button><button onClick={()=>layer(index,{x:50,y:72})}>Lower</button></div>
          <label>Entrance<select value={selected.animation} onChange={e=>layer(index,{animation:e.target.value as Layer["animation"]})}><option value="none">Cut</option><option value="fade">Fade</option><option value="rise">Rise</option><option value="snap">Snap</option><option value="wipe">Expand</option></select></label>
          <button className="wide" onClick={()=>commit({...d,layers:d.layers.map(l=>l.kind===selected.kind?{...l,...textStyle}:l)})}>Apply style to all {selected.kind}s</button>
          <div className="row"><button onClick={()=>{const value=JSON.stringify(textStyle);localStorage.setItem("studio-style",value);saveTemplate(value);notify("Style saved in this browser")}}>Save style</button>
            <button disabled={!template} onClick={()=>{const style=JSON.parse(template);if(![...builtins,...fonts].some(f=>f.id===style.font)){notify("Import this style’s font in this project first");return}layer(index,style)}}>Use style</button></div>
          <p>Drag text in the preview. Use Enter to break a long line.</p></>:<>
          <label>Framing<select value={d.framing} onChange={e=>commit({...d,framing:e.target.value as Edit["framing"]})}>
            <option value="fill">Fill canvas</option><option value="fit">Fit source</option><option value="inset">Editorial inset</option></select></label>
          <label>Source volume · {Math.round(shot.gain*100)}%<input type="range" min="0" max="1" step=".01" value={shot.gain} onChange={e=>change({gain:+e.target.value})}/></label>
          {(["zoom","endZoom"] as const).map((key,j)=><label key={key}>Zoom at {j?"end":"start"} · {Math.round(shot[key]*100)}%<input type="range" min="1" max="2" step=".01" value={shot[key]} onChange={e=>change({[key]:+e.target.value})}/></label>)}
          <div className="row"><button onClick={()=>{
            const preset=JSON.stringify({zoom:shot.zoom,endZoom:shot.endZoom,ease:shot.ease,keys:shot.keys.map(k=>({...k,t:(k.t-shot.a)/lengthOf(shot)}))})
            localStorage.setItem("studio-camera",preset);storeMotion(preset);notify("Camera motion saved in this browser")
          }}>Save motion</button><button disabled={!motion} onClick={()=>{
            const preset=JSON.parse(motion)
            change({...preset,keys:preset.keys.map((k:{t:number;z:number})=>({...k,t:shot.a+k.t*lengthOf(shot)}))})
          }}>Apply motion</button></div>
          <label>Camera easing<select value={shot.ease} onChange={e=>change({ease:e.target.value})}>{["linear","smooth","in","out","hold"].map(k=><option key={k}>{k}</option>)}</select></label>
          {atKey<0?<button disabled={now!==scene||keyTime<=shot.a||keyTime>=shot.b||shot.keys.length>=32} onClick={()=>change({keys:[...shot.keys,{t:keyTime,z:zoomValue}].sort((a,b)=>a.t-b.t)})}>◇ Add zoom key at playhead</button>:<>
            <label>◆ Zoom · {Math.round(shot.keys[atKey].z*100)}%<input type="range" min="1" max="2" step=".01" value={shot.keys[atKey].z} onChange={e=>change({keys:shot.keys.map((k,i)=>i===atKey?{...k,z:+e.target.value}:k)})}/></label>
            <button onClick={()=>change({keys:shot.keys.filter((_,i)=>i!==atKey)})}>Delete key</button></>}
          <div className="row"><button disabled={!scene} onClick={()=>arrange(-1)}><ChevronLeft/> Earlier</button><button disabled={scene===scenes.length-1} onClick={()=>arrange(1)}>Later <ChevronRight/></button></div>
          <button className="wide" onClick={()=>arrange(2)}><Copy/> Duplicate scene</button>
          <button className="wide" disabled={!scenes[scene+1]||Math.abs(scenes[scene+1].a-shot.b)>.001} title="Join adjacent source ranges using this scene’s volume" onClick={join}>Merge with next</button>
          <p>Drag diamonds to retime zoom keys. Drag either end of a video block to trim.</p></>}
        </>}<hr/><small>{d.generated?"Generated cut":"Source edit"} · layered mix</small>
        <p>{d.generated?"Cuts, zoom and audio apply to the rendered picture. Source drafts are saved separately.":"This export uses the picture, sound and layers in this timeline."}</p>
        <button onClick={()=>{commit(data.original);select(-1);seek(0,data.original)}}>Reset timeline</button>
      </aside>
    </div>
    <section className="timeline">
      <div className="bar">
        <button onClick={cut} title="Split at playhead · S"><Scissors/> Split</button>
        <button onClick={()=>add("caption")}><Plus/> Caption</button>
        <button onClick={()=>add("title")}><Type/> Title</button>
        <button onClick={remove} disabled={!media&&!selected&&scenes.length===1} title="Delete selected"><Trash2/></button>
        <span className="fill"/><small>Space · play &nbsp; S · split &nbsp; ← → · frame</small>
        <input aria-label="Timeline zoom" type="range" min={1} max={8} step={.25} value={scale} onChange={e=>zoom(+e.target.value)}/>
      </div>
      <div className="lanes">
        <div className="labels"><small>TIME</small>{labels.map((l,i)=><small key={l}>{i===1?<Volume2/>:<Layers/>}{l}</small>)}</div>
        <div className="scroll"><div className="tracks" ref={track} style={{width:scale*100+"%"}}>
          <div className="ruler" onPointerDown={e=>{
            play(false);const rect=track.current!.getBoundingClientRect()
            const scrub=(p:number)=>seek((p-rect.left)/rect.width*total)
            scrub(e.clientX);e.currentTarget.setPointerCapture(e.pointerId)
          }} onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))seek((e.clientX-e.currentTarget.getBoundingClientRect().left)/e.currentTarget.clientWidth*total)}}>
            {Array.from({length:Math.ceil(scale*10)},(_,i)=><span key={i} style={{left:pct(total*i/Math.ceil(scale*10))}}>{(total*i/Math.ceil(scale*10)).toFixed(1)}s</span>)}
          </div>
          <div className="lane">{scenes.map((part,i)=><div key={i} className={"blockcut "+(!selected&&!media&&scene===i?"chosen":"")} style={{left:pct(offset(scenes,i)),width:pct(lengthOf(part))}}
            onPointerDown={e=>{play(false);clearMedia();pick(i);select(-1);seek((e.clientX-track.current!.getBoundingClientRect().left)/track.current!.clientWidth*total)}}>
            {(["a","b"] as const).map(edge=><i key={edge} className={edge} onPointerDown={e=>{
              clearMedia();pick(i);select(-1);const width=track.current!.clientWidth
              drag(e,x=>{const next=trim(d,i,edge,part[edge]+x/width*total);mount(next);seek(offset(next.scenes,i)+(edge==="a"?0:lengthOf(next.scenes[i])-.03),next)})
            }}/>)}
            {part.keys.map((k,j)=><span className="diamond" title="Drag to retime zoom" key={j} style={{left:100*(k.t-part.a)/lengthOf(part)+"%"}} onPointerDown={e=>{
              clearMedia();select(-1);pick(i);seek(offset(scenes,i)+k.t-part.a)
              const w=track.current!.clientWidth
              drag(e,dx=>{
                const min=(part.keys[j-1]?.t??part.a)+.001,max=(part.keys[j+1]?.t??part.b)-.001
                if(min>=max)return
                const t=clamp(k.t+dx/w*total,min,max)
                mount({...d,scenes:scenes.map((x,n)=>n===i?{...part,keys:part.keys.map((point,q)=>q===j?{...point,t}:point)}:x)})
                seek(offset(scenes,i)+t-part.a)
              })
            }}>◆</span>)}
            {String(i+1).padStart(2,"0")} · {lengthOf(part).toFixed(2)}s</div>)}</div>
          <div className="lane">{scenes.map((part,i)=>{
            const n=180
            return <svg key={i} className="wave" viewBox={"0 0 "+n+" 36"} preserveAspectRatio="none" style={{left:pct(offset(scenes,i)),width:pct(lengthOf(part))}}
              onClick={()=>{clearMedia();select(-1);pick(i);play(false);seek(offset(scenes,i))}}>
              {Array.from({length:n},(_,j)=>{const p=Math.floor((part.a+lengthOf(part)*j/n)/(clip.end_time-clip.start_time)*data.peaks.length)
                const val=16*part.gain*(data.peaks[p]||0)/maxPeak
                return <line key={j} x1={j} x2={j} y1={18-val} y2={18+val} stroke="currentColor" strokeWidth=".7"/>})}</svg>})}</div>
          {["caption","title"].map(kind=><div className="lane" key={kind}>{d.layers.map((l,i)=>l.kind===kind&&
            <div key={i} title={l.text} className={"blockcut "+kind+(index===i?" chosen":"")} style={{left:pct(l.a),width:pct(l.b-l.a)}} onPointerDown={e=>moveText(e,i)}>
              <i className="a" onPointerDown={e=>moveText(e,i,"a")}/>{l.text}<i className="b" onPointerDown={e=>moveText(e,i,"b")}/></div>)}</div>)}
          {d.media.map((m,i)=><div className="lane" key={i}><div className={"blockcut imported "+m.kind+(mediaIndex===i?" chosen":"")} style={{left:pct(m.a),width:pct(m.b-m.a)}} onPointerDown={e=>{
            const edge=(e.target as HTMLElement).className
            const w=track.current!.clientWidth
            choose(i);select(-1);seek(m.a)
            drag(e,dx=>{
              const delta=dx/w*total,len=m.b-m.a,min=Math.min(.1,len)
              const a=clamp(m.a+delta,0,total-len)
              const shift=clamp(delta,Math.max(-m.a,m.kind==="image"?-total:-m.skip),len-min)
              row(i,edge==="a"?{a:m.a+shift,skip:m.kind==="image"?0:m.skip+shift}:edge==="b"?{b:clamp(m.b+delta,m.a+min,Math.min(total,m.a+m.length-m.skip))}:{a,b:a+len},true)
            })
          }}><i className="a"/>{m.name}<i className="b"/></div></div>)}
          <div className="head" style={{left:pct(time)}}/>
        </div></div>
      </div>
    </section>
  </div>
}
