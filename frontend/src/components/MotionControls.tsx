import {useState} from "react";

const styles = [
  ["off","Off"],["serif","Serif"],["bold","Bold"],["outline","Outline"]
];

export const defaults={layout:"center",typeface:"condensed",interpolation:"off",depth:"off",zoom:"off"};
type Motion = typeof defaults & {accent_word?:string};
const layouts=[["center","Centered line"],["lower","Lower line"],["behind","Behind only"],["preset","Preset captions"]];
const fonts=[["condensed","Impact","Impact"],["book","Baskerville","Baskerville Old Face"],["classic","Garamond","Garamond"],["modern","Gill Sans","Gill Sans MT"]];
export default function MotionControls({value,onChange,editor=false}:{
  value?:Motion; onChange?:(next:Motion)=>void; editor?:boolean
}){
  const [local,setLocal]=useState<Motion>(defaults);
  const choice=value||local;
  const update=(patch:Partial<Motion>)=>(onChange||setLocal)({...choice,...patch});
  return <fieldset className="col-span-full w-full min-w-0 rounded-xl border p-4 space-y-3">
    <legend className="px-2 text-sm font-semibold">Typography &amp; motion</legend>
    <input type="hidden" name="layout" value={choice.layout}/>
    <input type="hidden" name="typeface" value={choice.typeface}/>
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
      {layouts.map(([key,label])=><button key={key} type="button" aria-pressed={choice.layout===key}
        onClick={()=>update({layout:key,depth:key==="behind"?"serif":"off"})}
        className={"rounded-lg border py-2 px-1 text-sm "+(choice.layout===key?"border-primary bg-primary/10 font-semibold":"border-border")}>{label}</button>)}
    </div>
    {choice.layout!=="preset" && <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
      {fonts.map(([key,label,font])=><button type="button" key={key} aria-pressed={choice.typeface===key}
        className={"rounded-lg border py-3 text-xs "+(choice.typeface===key?"border-primary bg-primary/10":"border-border")}
        onClick={()=>update({typeface:key})}>
        <span className="block text-3xl mb-1" style={{fontFamily:font,fontWeight:key==="classic"?700:400}}>Aa</span>{label}</button>)}
    </div>}
    <div className="relative h-36 rounded-lg overflow-hidden bg-gradient-to-br from-[#65554a] via-[#292422] to-[#100f0e] text-[#faf5ed]">
      {choice.depth!=="off" && <span className="absolute inset-x-0 top-3 text-center text-4xl tracking-wide"
        style={{fontFamily:choice.depth==="serif"?fonts.find(f=>f[0]===choice.typeface)?.[2]:"Gill Sans MT",fontWeight:choice.depth==="bold"?700:400,color:choice.depth==="outline"?"transparent":"inherit",WebkitTextStroke:choice.depth==="outline"?"1px white":undefined}}>DISCIPLINE</span>}
      <span className="absolute left-1/2 -translate-x-1/2 top-7 w-12 h-16 bg-[#151211] rounded-[48%]"/>
      <span className="absolute left-1/2 -translate-x-1/2 top-[85px] w-40 h-28 bg-[#151211] rounded-[50%]"/>
      {choice.layout!=="behind" && <span style={{fontFamily:choice.layout==="preset"?"inherit":fonts.find(f=>f[0]===choice.typeface)?.[2],fontWeight:choice.typeface==="classic"?700:400}}
        className={"absolute inset-x-0 text-center text-xl drop-shadow-lg "+(choice.layout==="lower"?"bottom-3":"top-1/2 -translate-y-1/2")}>{choice.typeface==="condensed"?"SHOW UP":"Show up every day."}</span>}
    </div>
    <p className="text-xs text-muted-foreground">{choice.layout==="behind"?"Only selected words appear behind the speaker.":"Placement preview · select Off below for just one caption line."}</p>
    <div className="text-sm">Behind-speaker accents</div>
    <input type="hidden" name="depth" value={choice.depth}/>
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
      {styles.filter(([key])=>choice.layout!=="behind"||key!=="off").map(([key,title])=><button key={key} type="button" aria-pressed={choice.depth===key}
        onClick={()=>update({depth:key})}
        className={"rounded-lg border p-1.5 text-xs "+(choice.depth===key?"border-primary bg-primary/10 ring-1 ring-primary":"border-border")}>
        <span aria-hidden className="relative block rounded-md overflow-hidden h-16 bg-gradient-to-br from-stone-500 to-zinc-950 mb-1.5">
          {key!=="off" && <span className="absolute inset-x-0 top-2 text-2xl tracking-tight"
            style={{fontFamily:key==="serif"?"Georgia,serif":"Arial Black,sans-serif",color:key==="outline"?"transparent":key==="bold"?"#ffce99":"#fff9ed",WebkitTextStroke:key==="outline"?"1px white":undefined}}>FOCUS</span>}
          <span className="absolute left-1/2 -translate-x-1/2 top-4 rounded-full w-5 h-7 bg-zinc-950"/>
          <span className="absolute left-1/2 -translate-x-1/2 top-10 rounded-full w-16 h-12 bg-zinc-950"/>
        </span>{title}</button>)}
    </div>
    <p className="text-xs text-muted-foreground">With captions on, selected words appear behind the speaker for up to 1.55 seconds, at least 8 seconds apart.</p>
    <label className="block">Camera motion
      <select name="zoom" className="block w-full" value={choice.zoom} onChange={e=>update({zoom:e.target.value})}>
        <option value="off">Off</option><option value="soft">Slow push-in</option><option value="punch">Quick punch-in</option>
      </select>
    </label>
    <label className="block">Frame rate
      <select name="interpolation" className="block w-full" value={choice.interpolation} onChange={e=>update({interpolation:e.target.value})}>
        <option value="off">30 fps · standard</option><option value="fast">60 fps · fast blend</option><option value="flow">60 fps · motion compensated (slow)</option>
      </select>
    </label>
    {editor && (choice.depth!=="off"||choice.zoom!=="off") && <label className="block">Accent word
      <input className="block w-full" maxLength={16} value={choice.accent_word||""} placeholder="Auto · or type one spoken word" onChange={e=>update({accent_word:e.target.value})}/>
      <small className="text-muted-foreground">Use a word from the trimmed transcript. No match skips the accent and zoom. Render to see the result.</small>
    </label>}
  </fieldset>
}
