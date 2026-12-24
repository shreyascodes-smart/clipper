import {useState} from "react";

const styles = [
  ["off","Off"],["serif","Serif"],["bold","Bold"],["outline","Outline"]
];

type Motion = {depth:string; zoom:string; accent_word?:string};
export default function MotionControls({value,onChange,editor=false}:{
  value?:Motion; onChange?:(next:Motion)=>void; editor?:boolean
}){
  const [local,setLocal]=useState<Motion>({depth:"serif",zoom:"soft"});
  const choice=value||local;
  const update=(patch:Partial<Motion>)=>(onChange||setLocal)({...choice,...patch});
  return <fieldset className="col-span-full w-full min-w-0 rounded-xl border p-4 space-y-3">
    <legend className="px-2 text-sm font-semibold">Behind-speaker text</legend>
    <input type="hidden" name="depth" value={choice.depth}/>
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
      {styles.map(([key,title])=><button key={key} type="button" aria-pressed={choice.depth===key}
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
    {editor && (choice.depth!=="off"||choice.zoom!=="off") && <label className="block">Accent word
      <input className="block w-full" maxLength={16} value={choice.accent_word||""} placeholder="Auto · or type one spoken word" onChange={e=>update({accent_word:e.target.value})}/>
      <small className="text-muted-foreground">Use a word from the trimmed transcript. No match skips the accent and zoom. Render to see the result.</small>
    </label>}
  </fieldset>
}
