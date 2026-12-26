export type Scene={a:number;b:number;gain:number;zoom:number;endZoom:number;keys:{t:number;z:number}[];ease:string}
export type Media={file:string;name:string;kind:"image"|"video"|"audio";audio:boolean;length:number;a:number;b:number;skip:number;x:number;y:number;size:number;opacity:number;gain:number;mute:boolean;solo:boolean;hidden:boolean;fade:number}
export type Layer={a:number;b:number;x:number;y:number;size:number;font:string;color:string;text:string;kind:"title"|"caption";animation:"none"|"fade"|"rise"|"snap"|"wipe"}
export type Edit={generated?:string;separated?:boolean;scenes:Scene[];layers:Layer[];framing:"fit"|"fill"|"inset";media:Media[];master:number;sourceGain:number;sourceMute:boolean;sourceSolo:boolean;fast:boolean}
export function camera(s:Scene,t:number){
  const points=[{t:s.a,z:s.zoom},...s.keys,{t:s.b,z:s.endZoom}]
  const i=points.findIndex(p=>p.t>t)
  if(i<1)return t<=s.a?s.zoom:s.endZoom
  const a=points[i-1],b=points[i],p=(t-a.t)/(b.t-a.t)
  const f=({smooth:(1-Math.cos(Math.PI*p))/2,in:p*p,out:1-(1-p)**2,hold:0} as Record<string,number>)[s.ease]??p
  return a.z+(b.z-a.z)*f
}
export const clamp=(v:number,a:number,b:number)=>Math.max(a,Math.min(v,b))
export const lengthOf=(s:Scene)=>s.b-s.a
export const duration=(s:Scene[])=>s.reduce((a,b)=>a+lengthOf(b),0)
export const offset=(s:Scene[],i:number)=>duration(s.slice(0,i))
export const active=(s:Scene[],time:number)=>s.findIndex((_,i)=>time<offset(s,i+1)-.00001)
export const clock=(t:number)=>[Math.floor(t/60),Math.floor(t%60),Math.floor(t*100)%100].map(v=>String(v).padStart(2,"0")).join(":")

// Carry portions of caption and title tracks with the corresponding source ranges.
export function assemble(d:Edit,order:{index:number;scene:Scene}[]):Edit{
  let at=0
  const layers:Layer[]=[]
  for(const {index,scene} of order){
    const start=offset(d.scenes,index)+scene.a-d.scenes[index].a
    const end=start+lengthOf(scene)
    for(const l of d.layers){
      const a=Math.max(l.a,start),b=Math.min(l.b,end)
      if(b-a>.025) layers.push({...l,a:Math.max(0,at+(a-start)),b:at+(b-start)})
    }
    at+=lengthOf(scene)
  }
  return {...d,scenes:order.map(o=>o.scene),layers,media:d.media.filter(m=>m.a<at).map(m=>({...m,b:Math.min(m.b,at)}))}
}
export function trim(d:Edit,i:number,edge:"a"|"b",value:number){
  const order=d.scenes.map((scene,index)=>({scene,index}))
  const s=order[i].scene
  const v=edge==="a"?clamp(value,s.a,s.b-.1):clamp(value,s.a+.1,s.b)
  const z=camera(s,v)
  order[i].scene={...s,[edge]:v,[edge==="a"?"zoom":"endZoom"]:z,keys:s.keys.filter(k=>edge==="a"?k.t>v:k.t<v)}
  return assemble(d,order)
}
export function split(d:Edit,time:number){
  const i=active(d.scenes,time),s=d.scenes[i]
  if(!s||d.scenes.length>=64)return d
  const p=time-offset(d.scenes,i)
  if(p<.1||lengthOf(s)-p<.1)return d
  const zoom=camera(s,s.a+p)
  const scenes=d.scenes.slice()
  scenes.splice(i,1,{...s,b:s.a+p,endZoom:zoom,keys:s.keys.filter(k=>k.t<s.a+p)},{...s,a:s.a+p,zoom,keys:s.keys.filter(k=>k.t>s.a+p)})
  return {...d,scenes}
}
