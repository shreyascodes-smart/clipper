import {useEffect,useRef,useState} from "react";
import {Check,Pause,Play,RotateCcw,Sparkles} from "lucide-react";
import "./motion.css";

export const defaults={looks:"auto",variants:"false",layout:"match",typeface:"match",graphic:"match",interpolation:"off",depth:"match",zoom:"match"};
type Motion=typeof defaults & {accent_word?:string};
type Look={name:string;typeface:string;graphic:string;zoom:string;layout:string;tint:string};
type Catalog={looks:Record<string,Look>;fonts:Record<string,{family:string;size:number}>};
type Word={start:number;end:number;word:string};
type Plan={groups:{start:number;end:number;words:[number,number,string][]}[];cues:[number,string][];recommended:string};
type Source={file?:File|null;src?:string;start?:number;duration?:number;emphasis?:string;words?:Word[];captions?:boolean};
const graphics:Record<string,string>={editorial:"Inset editorial",still:"Clean cut",line:"Drawn underline",rise:"Soft rise",snap:"Scale in",track:"Word highlight",frame:"Sliding brackets"};
const cameras:Record<string,string>={off:"Locked",glide:"Push and hold",soft:"Slow push-in",punch:"Quick punch-in",drift:"Opening pullback"};
const layouts={center:"Centered line",lower:"Lower line",behind:"Behind speaker · adaptive",preset:"Legacy captions"};
const sample=["Winning starts","long before","the finish line.","It starts","with discipline."];
const clamp=(v:number)=>Math.max(0,Math.min(v,1));
const caps=(k:string)=>["condensed","heavy","franklin"].includes(k);
const fontStyle=(k:string)=>({fontStyle:k==="italic"?"italic":"normal",fontWeight:["bodoni","classic"].includes(k)?700:400});

function Preview({look,fonts,choice,file,src,start=0,plan,captions=true,duration=6}:Source & {look:Look;fonts:Catalog["fonts"];choice:Motion;plan?:Plan}) {
  const [url,setUrl]=useState("");
  const [failed,setFailed]=useState(false);
  const [time,setTime]=useState(0);
  const [playing,setPlaying]=useState(()=>!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [focus,setFocus]=useState(50);
  const [highlight,setHighlight]=useState(false);
  const cueAt=plan?.cues[plan.cues.length-1]?.[0]||0;
  const offset=highlight?Math.max(0,Math.min(duration-6,cueAt-3.6)):0;
  const origin=start+offset;
  const video=useRef<HTMLVideoElement>(null);
  useEffect(()=>{
    const local=file?URL.createObjectURL(file):"";
    setUrl(local||src||"");setFailed(false);setTime(0);
    return ()=>{if(local)URL.revokeObjectURL(local)};
  },[file,src,start]);
  const hasVideo=!!url&&!failed;
  const elapsed=useRef(0);
  function seek(t:number){
    elapsed.current=t;setTime(t);
    if(video.current?.readyState)video.current.currentTime=origin+t;
  }
  useEffect(()=>{seek(0)},[origin]);
  useEffect(()=>{
    const v=video.current;
    if(!playing){v?.pause();return}
    if(v)v.play().catch(e=>{if(e.name==="NotAllowedError")setPlaying(false)});
    let last=performance.now();
    const timer=setInterval(()=>{
      const now=performance.now();
      const t=v?Math.max(0,v.currentTime-origin):elapsed.current+(now-last)/1000;
      last=now;
      if(t>=6||v?.ended){seek(0);if(v?.paused)void v.play().catch(()=>setPlaying(false))}
      else {elapsed.current=t;setTime(t)}
    },40);
    return ()=>clearInterval(timer);
  },[playing,hasVideo,origin,url]);
  const t=time%6+offset;
  const group=plan?.groups.find(g=>g.start<=t&&g.end>t);
  const phase=group?(t-group.start)/Math.max(.01,group.end-group.start):(t%1.2)/1.2;
  const enter=1-Math.pow(1-clamp(phase*4.5),3);
  const key=look.typeface;
  const font=fonts[key]||fonts.condensed;
  const graphic=look.graphic;
  const phrase=sample[Math.floor((time%6)/1.2)];
  const index=group?group.words.filter(w=>w[0]<=t).length-1:Math.floor(phase*phrase.split(" ").length);
  const line=plan?(group?.words.map(w=>w[2]).join(" ")||""):phrase;
  const text=caps(key)?line.toUpperCase():line;
  const cosine=(p:number)=>(1+Math.cos(Math.PI*clamp(p)))/2;
  const cues=plan?.cues||[[3,"DISCIPLINE"] as [number,string]];
  const last=Math.max(1.2,(cues[cues.length-1]?.[0]||0)+.25);
  const span=Math.min(3.4,last);
  const cue=cues.find(([at])=>Math.abs(t-at)<3);
  const distance=cue?Math.abs(t-cue[0]-.32):4;
  const z=cues.length?({glide:.044*(1-cosine((t-last+span)/span)),drift:.032*cosine(t/4),
    soft:.036*cosine(distance/2.3),punch:.074*cosine(distance/1.45)} as Record<string,number>)[look.zoom]||0:0;
  const size=Math.min(font.size/10.8,150/Math.max(1,text.length));
  const depth=choice.depth==="match"?look.name==="Cinema inset":choice.depth!=="off";
  const inset=depth||look.name==="Cinema inset";
  const accent=choice.accent_word||cue?.[1]||"DISCIPLINE";
  const since=t-(cue?.[0]??-10)+.15;
  return <div className="look-preview">
    <div className={"look-stage"+(inset?" cinema-window":"")} aria-label="Portrait motion preview">
      <div className="look-shot" style={{transform:"scale("+(1/(1-2*z))+")"}}>
        {hasVideo?<video ref={video} src={url} muted playsInline preload="metadata" style={{objectPosition:focus+"% center"}}
          onLoadedMetadata={()=>seek(0)} onError={()=>setFailed(true)}/>:
          <svg viewBox="0 0 225 400" width="100%" height="100%" aria-hidden="true">
            <defs>
              <linearGradient id="dusk" x2="0" y2="1"><stop stopColor="#101625"/><stop offset=".39" stopColor="#aa6348"/><stop offset=".53" stopColor="#efad69"/><stop offset="1" stopColor="#12131b"/></linearGradient>
              <radialGradient id="glow"><stop stopColor="#ffd785" stopOpacity=".85"/><stop offset="1" stopColor="#ffd785" stopOpacity="0"/></radialGradient>
            </defs>
            <rect width="225" height="400" fill="url(#dusk)"/>
            <circle cx="128" cy="151" r="92" fill="url(#glow)"/><circle cx="128" cy="151" r="29" fill="#ffedba"/>
            <path fill="#784541" d="M0 138L27 147 65 173 89 160 112 167 138 179 199 140 225 146V400H0Z"/>
            <path fill="#432e35" d="M0 186L47 169 106 188 175 162 225 152V400H0Z"/>
            <path fill="#251f29" d="M0 159L33 175 89 182 153 210 225 198V400H0Z"/>
            <path fill="#10141e" d="M0 247L59 233 120 220 165 192 225 167V400H0Z"/>
            <path fill="#080c14" d="M0 233L103 266 225 310V400H0Z"/>
          </svg>}
      </div>
      {captions&&depth&&<span className="look-depth" style={{opacity:clamp(since*5)*clamp((1.55-since)*5),
        fontFamily:choice.depth==="serif"||choice.depth==="match"?font.family:"Impact, sans-serif",
        fontSize:Math.min(26,123/accent.length)+"cqw",transform:"translateX(-50%) scaleY(1.45)",transformOrigin:"top",
        color:choice.depth==="outline"?"transparent":"ivory",WebkitTextStroke:choice.depth==="outline"?"1px ivory":undefined}}>{accent.toUpperCase()}</span>}
      {captions&&text&&choice.layout!=="behind"&&<div className="look-caption" style={{top:graphic==="editorial"?"57%":look.layout==="lower"?(inset?"64%":"74.5%"):"50%",fontFamily:font.family,
        fontSize:size+"cqw",...fontStyle(key),color:look.tint,opacity:graphic==="rise"?enter:1,
        transform:"translate(-50%,-50%) translateY("+(graphic==="rise"?2*(1-enter):0)+"cqw) scale("+(graphic==="snap"?.92+.08*enter:1)+")"}}>
        {text.split(" ").map((w,i)=><span key={i} style={{color:graphic==="track"?(i!==index?"white":look.tint==="#FFFFFF"?"#FFDA68":look.tint):undefined}}>{i?" ":""}{w}</span>)}
        {graphic==="line"&&<i style={{transform:"scaleX("+enter+")"}}/>}
        {graphic==="frame"&&<b style={{insetInline:-2*enter+"cqw"}}/>}
      </div>}
      <span className="look-tag">{hasVideo?"SOURCE":"SAMPLE"} · 9:16</span>
    </div>
    <div className="flex items-center gap-2 py-2">
      <button type="button" aria-label={playing?"Pause preview":"Play preview"} onClick={()=>setPlaying(!playing)}>{playing?<Pause size={15}/>:<Play size={15}/>}</button>
      <input type="range" aria-label="Preview time" className="min-w-0 flex-1" min={0} max={5.99} step={.01} value={Math.min(time,5.99)} onChange={e=>{setPlaying(false);seek(+e.target.value)}}/>
      <button type="button" aria-label="Replay preview" onClick={()=>{seek(0);setPlaying(true)}}><RotateCcw size={14}/></button>
    </div>
    {hasVideo&&<label className="flex text-xs items-center gap-2">Preview crop<input type="range" className="min-w-0 flex-1" value={focus} onChange={e=>setFocus(+e.target.value)}/></label>}
    {cueAt>4&&duration>6&&<button type="button" className="text-xs underline mt-2" onClick={()=>{setHighlight(!highlight);setPlaying(true)}}>{highlight?"Preview opening":"Preview final accent"}</button>}
    <p className="text-xs text-muted-foreground mt-1">{failed?"Browser can’t preview this format. ":""}{plan?"Timed source words":"Sample text"} · 6s preview. {depth?"Placement is approximate. Export checks the speaker mask and keeps hard-to-read words in front.":"Final framing follows the export settings."}</p>
  </div>
}

export default function MotionControls({value,onChange,editor=false,...source}:Source & {
  value?:Motion; onChange?:(next:Motion)=>void; editor?:boolean
}){
  const [catalog,setCatalog]=useState<Catalog>();
  const [error,setError]=useState(false);
  const [local,setLocal]=useState<Motion>(defaults);
  const [multi,setMulti]=useState(false);
  const [active,setActive]=useState("");
  const choice=value||local;
  const [plan,setPlan]=useState<Plan>();
  const {words,start=0,duration=6,emphasis}=source;
  useEffect(()=>{
    if(!words?.length)return;
    const controller=new AbortController();
    const timer=setTimeout(()=>{
      const slice=words.filter(w=>w.end>start&&w.start<start+duration).slice(0,600)
        .map(w=>({word:w.word,start:w.start-start,end:w.end-start}));
      fetch("/api/looks/preview",{method:"POST",signal:controller.signal,headers:{"Content-Type":"application/json"},
        body:JSON.stringify({words:slice,duration,emphasis,accent_word:choice.accent_word})})
        .then(r=>r.ok?r.json():undefined).then(setPlan).catch(()=>{if(!controller.signal.aborted)setPlan(undefined)});
    },180);
    return ()=>{clearTimeout(timer);controller.abort()};
  },[words,start,duration,emphasis,choice.accent_word]);
  const update=(patch:Partial<Motion>)=>(onChange||setLocal)({...choice,...patch});
  useEffect(()=>{fetch("/api/looks").then(r=>{if(!r.ok)throw Error();return r.json()}).then(setCatalog).catch(()=>setError(true))},[]);
  if(!catalog)return <div className="col-span-full text-sm">{error?"Look library unavailable. Reload after starting the backend.":"Loading looks…"}</div>;
  const {looks,fonts}=catalog;
  const selected=choice.looks.split(",").filter(k=>k in looks);
  const current=(selected.includes(active)?active:selected[0])||plan?.recommended||"gold";
  const base=looks[current];
  const look={...base};
  for(const k of ["layout","typeface","graphic","zoom"] as const)if(choice[k]!=="match")look[k]=choice[k];
  function choose(k:string){
    const list=multi?(selected.includes(k)?selected.filter(a=>a!==k):[...selected,k]):[k];
    setActive(k);
    update({...defaults,looks:list.join(",")||"auto",variants:list.length>1?choice.variants:"false",interpolation:choice.interpolation,accent_word:""});
  }
  function select(field:keyof typeof defaults,label:string,items:Record<string,string>,match=true){
    return <label>{label}<select className="block w-full" value={choice[field]} onChange={e=>{
      const key=e.target.value;
      update({[field]:key,...(field==="layout"?{depth:key==="behind"?"serif":"off"}:{})});
    }}>{match&&<option value="match">Follow look</option>}{Object.entries(items).map(([k,name])=><option value={k} key={k}>{name}</option>)}</select></label>
  }
  return <fieldset className="looks col-span-full panel p-4 w-full min-w-0">
    {Object.entries(choice).map(([name,v])=><input type="hidden" key={name} name={name} value={v||""}/>)}
    <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
      <strong className="flex items-center gap-2"><Sparkles size={17} className="text-primary"/>Typography &amp; motion</strong>
      {!editor&&<label className="text-xs flex items-center gap-2"><input type="checkbox" checked={multi} onChange={e=>{
        setMulti(e.target.checked);if(!e.target.checked&&selected.length>1)update({looks:current,variants:"false"});
      }}/>Select multiple</label>}
    </div>
    <div className="look-layout">
      <Preview {...source} plan={plan} look={look} fonts={fonts} choice={choice}/>
      <div className="min-w-0">
        <button type="button" className="look-auto" aria-pressed={!selected.length} onClick={()=>{setMulti(false);update({...defaults,interpolation:choice.interpolation,accent_word:""})}}>
          <strong>Auto · match the moment</strong>
          <span>Chooses by pace, question, emotion and takeaway.</span>
        </button>
        <div className="look-cards">
          {Object.entries(looks).map(([k,item])=><button type="button" key={k} aria-pressed={selected.includes(k)} onClick={()=>choose(k)}>
            <span className="flex items-center justify-between">{item.name}{selected.includes(k)&&<Check size={13}/>}</span>
            <strong style={{fontFamily:fonts[item.typeface].family,...fontStyle(item.typeface),color:item.tint}}>{caps(item.typeface)?"BELIEVE":k==="inset"?"MINDSET":"Believe"}</strong>
            <span>{graphics[item.graphic]}</span>
          </button>)}
        </div>
        <div className="text-xs mt-3 leading-relaxed">
          {selected.length>1?<><label>Preview <select aria-label="Preview look" value={current} onChange={e=>setActive(e.target.value)}>{selected.map(k=><option key={k} value={k}>{looks[k].name}</option>)}</select></label>
            <label className="flex items-center gap-2 mt-2"><input type="checkbox" checked={choice.variants==="true"} onChange={e=>update({variants:String(e.target.checked)})}/>Export all {selected.length} looks per moment</label>
            {choice.variants!=="true"&&<p>One export per moment, matched from your selection.</p>}</>:<b>{selected.length?look.name:"Auto example · "+look.name}</b>}
          <p className="text-muted-foreground">{fonts[look.typeface]?.family} · {graphics[look.graphic]} · {cameras[look.zoom]}</p>
        </div>
      </div>
    </div>
    <details className="mt-4 border-t pt-3" open={editor||undefined}>
      <summary className="cursor-pointer text-sm font-medium">Customize font, graphics, placement &amp; camera</summary>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3 text-sm">
        {select("typeface","Typeface",Object.fromEntries(Object.entries(fonts).map(([k,f])=>[k,f.family+(k==="italic"?" Italic":"")])))}
        {select("graphic","Motion graphic",graphics)}
        {select("layout","Caption placement",layouts)}
        {select("zoom","Camera motion",cameras)}
        {select("depth","Behind-speaker accents",{...(choice.layout==="behind"?{}:{match:"Follow look",off:"Off"}),serif:"Selected font",bold:"Bold",outline:"Outline"},false)}
        {select("interpolation","Frame rate",{off:"30 fps · standard",fast:"60 fps · fast blend",flow:"60 fps · motion compensated"},false)}
        {editor&&<label>Accent word<input className="input" maxLength={16} value={choice.accent_word||""} placeholder="Auto · or one spoken word" onChange={e=>update({accent_word:e.target.value})}/></label>}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">Overrides apply to all selected looks. Picking a new look resets them. Legacy captions use the finish’s own typography.</p>
    </details>
  </fieldset>
}
