export type Scene={a:number;b:number;gain:number;zoom:number;endZoom:number}
export type Layer={a:number;b:number;x:number;y:number;size:number;font:string;color:string;text:string;kind:"title"|"caption";animation:"none"|"fade"|"rise"}
export type Edit={scenes:Scene[];layers:Layer[];framing:"fit"|"fill"|"inset"}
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
  return {...d,scenes:order.map(o=>o.scene),layers}
}
export function trim(d:Edit,i:number,edge:"a"|"b",value:number){
  const order=d.scenes.map((scene,index)=>({scene,index}))
  const s=order[i].scene
  const v=edge==="a"?clamp(value,s.a,s.b-.1):clamp(value,s.a+.1,s.b)
  const z=s.zoom+(s.endZoom-s.zoom)*(v-s.a)/lengthOf(s)
  order[i].scene={...s,[edge]:v,[edge==="a"?"zoom":"endZoom"]:z}
  return assemble(d,order)
}
export function split(d:Edit,time:number){
  const i=active(d.scenes,time),s=d.scenes[i]
  if(!s||d.scenes.length>=64)return d
  const p=time-offset(d.scenes,i)
  if(p<.1||lengthOf(s)-p<.1)return d
  const zoom=s.zoom+(s.endZoom-s.zoom)*p/lengthOf(s)
  const scenes=d.scenes.slice()
  scenes.splice(i,1,{...s,b:s.a+p,endZoom:zoom},{...s,a:s.a+p,zoom})
  return {...d,scenes}
}
