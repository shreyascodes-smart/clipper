import { useEffect, useState, useRef, useCallback } from "react";
import MotionControls from "../components/MotionControls";
import { useParams } from "react-router-dom";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { ArrowLeft, Play, Pause, SkipBack, SkipForward, Volume2, VolumeX } from "lucide-react";

const STYLES = ["impact","story",
  "clean-minimal", "cinematic", "modern-podcast", "bold-creator", "high-contrast",
  "editorial", "documentary", "dynamic-word-pop", "minimal-white", "premium-motion",
];
const MODES = ["impact","story","auto", "center", "face", "custom", "dynamic", "blur","speaker","duet"];

export default function ClipEditorPage() {
  const { id } = useParams();
  const [clip, setClip] = useState<any>(null);
  const [source,setSource]=useState("");
  const [settings, setSettings] = useState<any>({
    width: 1080, height: 1920, fps: 30, reframe_mode: "auto",
    caption_style: "clean-minimal", burn_captions: true,
  });
  const [draft, setDraft] = useState<any[]>([]);
  const [history, setHistory] = useState<any[][]>([]);
  const [editingWord, setEditingWord] = useState<number | null>(null);
  const [status, setStatus] = useState<string>("");
  const [voice,setVoice] = useState({online:false,voice:"",text:"",rate:0,volume:100,pitch:0});
  const [sample,setSample] = useState("");
  const [sentence,setSentence] = useState("");
  const [speechStatus,setSpeechStatus] = useState("");
  async function previewSpeech(){
    setSpeechStatus("Generating…");
    try {
      const response=await fetch('/api/clips/'+id+'/narration',{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(voice)});
      const result=await response.json();
      if(!response.ok) throw Error(result.detail);
      setSample(result.file);
      setSpeechStatus("");
    } catch(e){setSpeechStatus(String(e))}
  }
  const [saved, setSaved] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [volume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [trimStart, setTrimStart] = useState<number>(0);
  const [trimEnd, setTrimEnd] = useState<number>(0);
  const [draggingTrim, setDraggingTrim] = useState<"start" | "end" | null>(null);
  const [draggingKf, setDraggingKf] = useState<{
    i: number; side: "start" | "end" | "move";
    s: number; e: number; mouseStartX: number;
  } | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const rafRef = useRef<number | null>(null);
  const highlightIdx = useRef<number>(-1);
  const timelineRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    load();
  }, [id]);

  async function load() {
    const c = await api.getClip(id!);
    setClip(c);
    api.getProject(c.project_id).then(p=>{
      if(p.source_path)setSource("/api/data/projects/"+c.project_id+"/source/"+encodeURIComponent(p.source_path.replaceAll("\\","/").split("/").pop()||""));
    }).catch(()=>setSource(""));
    setSettings({width:c.width,height:c.height,fps:c.fps,caption_style:"clean-minimal",reframe_mode:"auto",...c.settings});
    setSample(c.settings?.narration||"");
    setTrimStart(c.start_time || 0);
    setTrimEnd(c.end_time || 0);
    
    if (c.settings?.edited_words) {
      setDraft(c.settings.edited_words.filter((w:any)=>w.end>c.start_time&&w.start<c.end_time));
      return;
    }
    // Try loading edited transcript first, fall back to original
    try {
      const editedTr = await fetch(`/api/data/projects/${c.project_id}/transcripts/words_edited.json`);
      if (editedTr.ok) {
        const data = await editedTr.json();
        const ws = data.words.filter((w: any) => w.start >= (c.start_time || 0) && w.start <= (c.end_time || 0));
        setDraft(ws.map((w: any) => ({ ...w })));
        return;
      }
    } catch (e) { /* edited version doesn't exist yet */ }
    
    // Load original transcript
    try {
      const tr = await fetch(`/api/data/projects/${c.project_id}/transcripts/words.json`);
      if (tr.ok) {
        const data = await tr.json();
        const ws = data.words.filter((w: any) => w.start >= (c.start_time || 0) && w.start <= (c.end_time || 0));
        setDraft(ws.map((w: any) => ({ ...w })));
      }
    } catch (e) { /* transcript may not exist yet */ }
  }

  function pushHistory() {
    setHistory((h) => [...h.slice(-19), draft.map((w: any) => ({ ...w }))]);
  }

  function updateWord(i: number, field: string, value: any) {
    pushHistory();
    const next = draft.map((w, idx) => idx === i ? { ...w, [field]: value } : w);
    setDraft(next);
  }

  /* set a word's timing without history (used during live drag) */
  function moveWordTime(i: number, field: string, value: any) {
    setDraft(draft.map((w, idx) => idx === i ? { ...w, [field]: value } : w));
  }

  function undo() {
    if (history.length === 0) return;
    const prev = history[history.length - 1];
    setHistory((h) => h.slice(0, -1));
    setDraft(prev);
  }

  function timeStr(t: number) {
    const m = Math.floor(t / 60);
    const s = Math.floor(t % 60);
    const cs = Math.round((t % 1) * 100);
    return `${m}:${s.toString().padStart(2, "0")}.${cs.toString().padStart(2, "0")}`;
  }

  /* ---------- video playback ---------- */
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    if (playing) v.play().catch(() => setPlaying(false));
    else v.pause();
    if (muted) { v.muted = true; v.volume = 1; }
    else { v.muted = false; v.volume = volume; }

  }, [playing, volume, muted, clip]);

  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;
    const onTime = () => setCurrentTime(v.currentTime);
    const play=()=>setPlaying(true), pause=()=>setPlaying(false);
    v.addEventListener("timeupdate",onTime);
    v.addEventListener("play",play);
    v.addEventListener("pause",pause);
    return ()=>{v.removeEventListener("timeupdate",onTime);v.removeEventListener("play",play);v.removeEventListener("pause",pause)};
  }, [clip]);

  useEffect(() => {
    if (!playing || !videoRef.current) return;
    rafRef.current = requestAnimationFrame(loop);
    return () => { if (rafRef.current) cancelAnimationFrame(rafRef.current); };
    function loop() {
      const v = videoRef.current;
      if (!v) return;
      // highlight the word currently under the playhead
      const idx = draft.findIndex((w: any) => w.start <= v.currentTime+trimStart && v.currentTime+trimStart <= w.end);
      if (idx !== highlightIdx.current) {
        highlightIdx.current = idx;
        // only re-render when the highlighted word actually changes
      }
      rafRef.current = requestAnimationFrame(loop);
    }
  }, [playing, draft,trimStart]);

  const togglePlay = useCallback(() => setPlaying((p) => !p), []);
  const skip = useCallback((delta: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, Math.min(v.duration || 0, v.currentTime + delta));
  }, []);
  const seek = useCallback((t: number) => {
    const v = videoRef.current;
    if (v) v.currentTime = t;
  }, []);

  /* ---------- drag-to-trim ---------- */

  const handleTrimStart = useCallback((e: React.MouseEvent, side: "start" | "end") => {
    e.preventDefault();
    setDraggingTrim(side);
  }, []);

  const handleTrimMove = useCallback((e: MouseEvent) => {
    if (!draggingTrim || !clip) return;
    const target = videoRef.current;
    if (!target) return;
    const rect = target.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const span = clip.end_time - clip.start_time;
    const value = clip.start_time + x * span;
    if (draggingTrim === "start") {
      setTrimStart(Math.min(value, trimEnd - 0.5));
    } else {
      setTrimEnd(Math.max(value, trimStart + 0.5));
    }
  }, [draggingTrim, clip, trimStart, trimEnd]);

  const handleTrimEnd = useCallback(async () => {
    if (!draggingTrim || !clip) return;
    setDraggingTrim(null);
  }, [draggingTrim, clip]);

  /* keyboard shortcuts: space play/pause, left/right skip, j/l skip, mute m */
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (e.code === "Space") { e.preventDefault(); togglePlay(); }
      else if (e.code === "ArrowLeft") { e.preventDefault(); skip(-5); }
      else if (e.code === "ArrowRight") { e.preventDefault(); skip(5); }
      else if (e.code === "KeyJ") skip(-5);
      else if (e.code === "KeyL") skip(5);
      else if (e.code === "KeyM") { e.preventDefault(); setMuted((m) => !m); }
      else if (e.code === "Digit0" || e.code === "Numpad0") { e.preventDefault(); seek(0); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [togglePlay, skip, seek]);

  /* global drag for trim handles (works when cursor leaves the handle) */
  useEffect(() => {
    const onMove = (e: MouseEvent) => handleTrimMove(e);
    const onUp = () => { if (draggingTrim) handleTrimEnd(); };
    if (draggingTrim) {
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    }
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [draggingTrim, handleTrimMove, handleTrimEnd]);

  /* ---------- caption keyframes (word timing) ---------- */

  const handleKfStart = useCallback((e: React.MouseEvent, i: number, side: "start" | "end" | "move") => {
    e.preventDefault();
    e.stopPropagation();
    pushHistory();
    const w = draft[i];
    setDraggingKf({ i, side, s: w.start, e: w.end, mouseStartX: e.clientX });
  }, [draft]);

  const handleKfMove = useCallback((e: MouseEvent) => {
    if (!draggingKf || !clip || !timelineRef.current) return;
    const rect = timelineRef.current.getBoundingClientRect();
    const span = (clip.end_time || 0) - (clip.start_time || 0);
    if (span <= 0) return;
    const dx = (e.clientX - draggingKf.mouseStartX) / rect.width;
    const dt = dx * span;
    let ns = draggingKf.s, ne = draggingKf.e;
    const w = draft[draggingKf.i];
    const minDur = 0.1;
    if (draggingKf.side === "start") {
      ns = Math.max((clip.start_time || 0), Math.min(draggingKf.s + dt, w.end - minDur));
    } else if (draggingKf.side === "end") {
      ne = Math.min((clip.end_time || 0), Math.max(draggingKf.e + dt, w.start + minDur));
    } else {
      ns = Math.max((clip.start_time || 0), draggingKf.s + dt);
      ne = Math.min((clip.end_time || 0), draggingKf.e + dt);
    }
    moveWordTime(draggingKf.i, "start", ns);
    moveWordTime(draggingKf.i, "end", ne);
  }, [draggingKf, clip, draft]);

  const handleKfEnd = useCallback(() => {
    setDraggingKf(null);
  }, []);

  /* global drag for keyframes */
  useEffect(() => {
    const onMove = (e: MouseEvent) => handleKfMove(e);
    const onUp = () => { if (draggingKf) handleKfEnd(); };
    if (draggingKf) {
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    }
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [draggingKf, handleKfMove, handleKfEnd]);

  async function saveTranscript() {
    if (!clip) return;
    const full = draft.map((w: any) => ({ 
      word: w.word, 
      start: w.start, 
      end: w.end, 
      speaker: w.speaker || null 
    }));
    try {
      // Save word-level transcript to persistent JSON file
      const nextSettings = {...settings, edited_words: full};
      await api.updateClip(clip.id, {settings: nextSettings});
      setSettings(nextSettings);
      
      // Also update candidate excerpt for backward compatibility
      if(clip.candidate_id) await api.updateCandidate(clip.project_id, clip.candidate_id, {
        transcript_excerpt: full.map((w) => w.word).join(" "),
      });
      
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch (e) {
      setStatus("Save failed");
      console.error("Transcript save error:", e);
    }
  }
  
  async function saveAndRender() {
    if (!clip) return;
    setStatus("Saving settings…");
    
    // Update clip settings and include edited transcript
    await api.updateClip(clip.id, {
      start_time: trimStart,
      end_time: trimEnd,
      width: settings.width,
      height: settings.height,
      fps: settings.fps,
      settings: { 
        ...settings, 
        edited_words: draft,
      },
    });
    
    // Rerender the SAME clip (not create a new one)
    setStatus("Rerendering clip…");
    await api.rerenderClip(clip.id);
    window.location.assign("/projects/"+clip.project_id+"/analysis");
  }

  return (
    <div className="flex flex-col h-full gap-4">
      <div className="flex items-center gap-2">
        <ArrowLeft className="w-4 h-4 cursor-pointer hover:text-primary" onClick={() => (window as any).history.back()} />
        <h2 className="text-xl font-semibold">Clip Editor</h2>
      </div>
      {!clip && <div className="text-muted-foreground">Loading…</div>}
      {clip && (
        <div className="grid gap-4">
          <div className="col-span-2 panel p-4 relative">
            <div className="relative">
              <video
                ref={videoRef}
                className="w-full h-72 object-contain bg-black rounded-xl"
                src={`/api/data/projects/${clip.project_id}/clips/${clip.id}.mp4`}
                controls
              />
              {/* timeline scrubber + drag-to-trim handles */}
              <div className="absolute bottom-0 left-0 right-0 h-4 bg-black/60 flex items-center">
                {/* seek scrubber (full range) */}
                <input
                  type="range"
                  min="0"
                  max={clip.duration}
                  step="0.1"
                  value={currentTime}
                  onChange={(e) => seek(Number(e.target.value))}
                  className="flex-1 h-1 accent-primary cursor-pointer -mt-1"
                />
                {(["start","end"] as const).map(side=><button key={side} title={"Drag "+side} className="absolute w-2 h-6 bg-primary border border-white cursor-col-resize"
                  style={{left:Math.min(99,100*((side==="start"?trimStart:trimEnd)-clip.start_time)/clip.duration)+"%"}}
                  onMouseDown={e=>handleTrimStart(e,side)}/>)}
              </div>
              <div className="absolute inset-0 flex items-center justify-center gap-2 pointer-events-none">
                {playing ? (
                  <Pause className="w-10 h-10 text-white/90 drop-shadow" />
                ) : (
                  <Play className="w-10 h-10 text-white/90 drop-shadow" />
                )}
              </div>
            </div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-xs font-mono">
                <span>{timeStr(trimStart)}</span> / <span className="text-muted-foreground">{timeStr(trimEnd)}</span>
                <span className="ml-2 text-[10px] text-muted-foreground">{((trimEnd || 0) - (trimStart || 0)).toFixed(1)}s</span>
              </div>
              <div className="flex items-center gap-2">
                <Button size="sm" variant="outline" onClick={() => skip(-5)}>
                  <SkipBack className="w-3 h-3" /> -5s
                </Button>
                <Button size="sm" onClick={togglePlay}>
                  {playing ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}{playing ? " Pause" : " Play"}
                </Button>
                <Button size="sm" variant="outline" onClick={() => skip(5)}>
                  +5s <SkipForward className="w-3 h-3" />
                </Button>
                <Button size="sm" variant="outline" onClick={() => setMuted((m) => !m)}>
                  {muted ? <VolumeX className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
                </Button>
                <Button size="sm" onClick={() => seek(0)}>
                  <span className="text-xs font-mono">↺ 0:00</span>
                </Button>
                <Button size="sm" onClick={() => (window as any).location.reload()}>Refresh</Button>
              </div>
            </div>
          </div>

          <div className="col-span-2 grid gap-4 md:grid-cols-4">
            <div className="col-span-4 panel p-4">
              <div className="flex items-center justify-between mb-3">
                <span className="font-semibold">Transcript — word-level timing</span>
                <div className="flex gap-2">
                  <Button size="sm" onClick={saveTranscript}>{saved ? "Saved" : "Save"}</Button>
                  <Button size="sm" variant="outline" onClick={undo}>Undo</Button>
                </div>
              </div>
              <details className="mb-4"><summary className="cursor-pointer" onClick={()=>setSentence(draft.map(w=>w.word.trim()).join(" "))}>Edit as text</summary>
                <textarea className="bg-secondary w-full p-3" rows={4} value={sentence} onChange={e=>setSentence(e.target.value)}/>
                <Button disabled={!sentence.trim()||!draft.length} onClick={()=>{
                  pushHistory();
                  const tokens=sentence.trim().split(/\s+/);
                  const edges=(i:number)=>{
                    const position=i*draft.length/tokens.length;
                    const current=draft[Math.floor(position)];
                    return current?current.start+(current.end-current.start)*(position%1):draft[draft.length-1].end;
                  };
                  setDraft(tokens.map((word,i)=>tokens.length===draft.length?{...draft[i],word,editText:undefined}:{word,start:edges(i),end:edges(i+1)}));
                }}>Apply text</Button>
                <p className="text-xs">Changing word count redistributes timings. Review the word track before saving.</p>
              </details>
              <div className="h-64 overflow-y-auto grid gap-1">
                {draft.map((w, i) => (
                  <div key={i} className={`flex items-center gap-2 border-b border-border pb-1 last:border-0 transition ${i === highlightIdx.current ? "bg-primary/20 border-primary/50" : ""}`}>
                    <span className="w-16 text-xs font-mono text-muted-foreground">{timeStr(w.start)}</span>
                    <input
                      value={editingWord === i ? (w.editText || w.word) : w.word}
                      onChange={(e) => {
                        if (editingWord !== i) pushHistory();
                        setEditingWord(i);
                        updateWord(i, "editText", e.target.value);
                      }}
                      onBlur={() => {
                        if (editingWord === i && w.editText != null) {
                          updateWord(i, "word", w.editText);
                          setEditingWord(null);
                        }
                      }}
                      className={`flex-1 text-sm bg-background border border-input rounded px-2 py-1 focus:outline-none focus:ring-1 focus:ring-primary ${i === highlightIdx.current ? "font-semibold text-primary" : ""}`}
                    />
                    <span className="w-16 text-xs font-mono text-muted-foreground">{timeStr(w.end)}</span>
                    <Input value={w.speaker || ""} onChange={(e) => updateWord(i, "speaker", e.target.value)} placeholder="speaker" />
                  </div>
                ))}
              </div>
            </div>

            <div className="col-span-4 panel p-4">
              <div className="flex items-center justify-between mb-3">
                <span className="font-semibold">Caption keyframes — word timing</span>
                <p className="text-xs text-muted-foreground">Drag edges to retime, drag body to shift. Applied on render.</p>
              </div>
              {clip && draft.length > 0 ? (
                <div ref={timelineRef} className="relative h-24 border border-border rounded-lg overflow-hidden bg-background/20">
                  {/* time ruler */}
                  <div className="absolute top-0 left-0 right-0 h-4 pointer-events-none flex items-end">
                    {[0, 5, 10, 15, 20, 25, 30].map((mark) => {
                      const cs = clip.start_time || 0;
                      const ce = clip.end_time || cs + 10;
                      const span = ce - cs;
                      if (mark < cs || mark > ce) return null;
                      const left = ((mark - cs) / span) * 100;
                      return (
                        <div key={mark} className="absolute left-0" style={{ left: `${left}%`, transform: "translateX(-50%)" }}>
                          <div className="w-px h-2 bg-border absolute bottom-0 left-1/2 -translate-x-1/2" />
                          <span className="text-[10px] text-muted-foreground absolute bottom-full mb-1 whitespace-nowrap">{mark}s</span>
                        </div>
                      );
                    })}
                  </div>
                  {/* word tracks */}
                  <div className="absolute top-5 left-0 right-0 h-14">
                    {draft.map((w, i) => {
                      const cs = clip.start_time || 0;
                      const ce = clip.end_time || cs + 10;
                      const span = ce - cs;
                      const left = ((w.start - cs) / span) * 100;
                      const width = Math.max(((w.end - w.start) / span) * 100, 1.5);
                      const active = draggingKf?.i === i;
                      return (
                        <div
                          key={i}
                          className="absolute top-1/2 -translate-y-1/2"
                          style={{ left: `${left}%`, width: `${width}%` }}
                        >
                          {/* start edge */}
                          <div
                            className="w-1.5 bg-primary absolute left-0 top-0 bottom-0 cursor-col-resize"
                            onMouseDown={(e) => handleKfStart(e, i, "start")}
                          />
                          {/* end edge */}
                          <div
                            className="w-1.5 bg-primary absolute right-0 top-0 bottom-0 cursor-col-resize"
                            onMouseDown={(e) => handleKfStart(e, i, "end")}
                          />
                          {/* body (move) */}
                          <div
                            className="h-6 bg-primary/10 border border-primary/40 rounded-md flex items-center justify-center text-[10px] font-mono text-primary cursor-grab active:cursor-grabbing overflow-hidden truncate"
                            style={{
                              left: "1.5px",
                              right: "1.5px",
                              top: "50%",
                              transform: "translateY(-50%)",
                              position: "absolute",
                              background: active ? "rgba(99, 102, 241, 0.35)" : undefined,
                            }}
                            onMouseDown={(e) => handleKfStart(e, i, "move")}
                            title={`${w.word} ${timeStr(w.start)} → ${timeStr(w.end)}`}
                          >
                            {w.word}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <div className="text-xs text-muted-foreground text-center py-4">No words to time.</div>
              )}
            </div>

            <div className="col-span-2 panel p-4">
              <label className="block mb-4">Finish
                <select className="block w-full" value={settings.finish==="smooth"?"motion":settings.finish||"off"} onChange={e=>setSettings({...settings,finish:e.target.value})}>
                  <option value="speaker-cut">Speaker cut · full frame, original audio</option>
                  <option value="cinema">Cinematic · music and SFX</option><option value="cinema-dry">Cinematic · original audio</option>
                  <option value="editorial">Editorial</option><option value="motion">Kinetic</option><option value="natural">Natural</option><option value="off">Original look</option>
                </select>
              </label>
              <MotionControls editor src={source} start={trimStart} duration={trimEnd-trimStart} emphasis={settings.emphasis} words={draft} captions={settings.burn_captions}
                value={{looks:settings.looks||"auto",graphic:settings.graphic||"still",variants:"false",layout:settings.layout||"preset",typeface:settings.typeface||"book",interpolation:settings.interpolation||(settings.fps===60?"fast":"off"),depth:settings.depth||"off",zoom:settings.zoom||"off",accent_word:settings.accent_word}}
                onChange={motion=>setSettings({...settings,...motion,look_name:undefined,fps:motion.interpolation==="off"?30:60})}/>
              <div className="font-semibold my-3">Caption style</div>
              <div className="grid gap-2 grid-cols-3">
                {STYLES.map((s) => (
                  <Button key={s} size="sm" variant={settings.caption_style === s ? "default" : "outline"} onClick={() => setSettings({ ...settings, caption_style: s })}>{s}</Button>
                ))}
                <div className="col-span-3 grid grid-cols-2 gap-3">
                  <label>Font <select className="bg-secondary" value={settings.font||"Inter"} onChange={e=>setSettings({...settings,font:e.target.value})}>{["Inter","Arial","Georgia","Verdana","Nirmala UI"].map(f=><option key={f}>{f}</option>)}</select></label>
                  {Object.entries({size:[28,108,settings.caption_style==="impact"?91:settings.caption_style==="story"?73:52],outline:[0,9,3],shadow:[0,8,1],marginv:[80,1520,["impact","story"].includes(settings.caption_style)?960:140]}).map(([key,[min,max,v]])=><label key={key}>{key==="marginv"?"Bottom margin":key} <input type="range" min={min} max={max} value={settings[key]??v} onChange={e=>setSettings({...settings,[key]:Number(e.target.value)})}/> {settings[key]??v}</label>)}
                  {["color","highlight"].map(key=><label key={key}>{key} <input type="color" value={settings[key]||(key==="color"?"#ffffff":"#ffcc33")} onChange={e=>setSettings({...settings,[key]:e.target.value})}/></label>)}
                </div>
                {/* caption burn-in preview */}
                <div className="col-span-3 bg-black rounded p-4 text-center" style={{fontFamily:settings.font||"Inter",color:settings.color||"white",fontSize:(settings.size||52)/2,textShadow:"0 2px "+(settings.shadow??1)+"px black"}}>
                  {draft.filter(w=>w.end>=trimStart+currentTime).slice(0,3).map((w,i)=><span key={i} style={{color:i===0?settings.highlight:undefined}}>{w.word} </span>)}
                </div>
              </div>
            </div>

            <div className="col-span-2 panel p-4">
              <div className="font-semibold mb-3">Reframing</div>
              <p className="text-xs text-muted-foreground mb-2">Speaker follows visible mouth movement. Duet stacks two people in a vertical clip when both faces stay visible.</p>
              <div className="space-y-2">
                {MODES.map((m) => (
                  <Button key={m} size="sm" variant={settings.reframe_mode === m ? "default" : "outline"} onClick={() => setSettings({ ...settings, reframe_mode: m })}>
                    {m}
                  </Button>
                ))}
                {settings.reframe_mode === "custom" && (
                  <div className="flex gap-2 mt-2">
                    <Input type="number" value={settings.crop_x ?? ""} onChange={(e) => setSettings({ ...settings, crop_x: e.target.value ? Number(e.target.value) : null })} placeholder="x 0-1" />
                    <Input type="number" value={settings.crop_y ?? ""} onChange={(e) => setSettings({ ...settings, crop_y: e.target.value ? Number(e.target.value) : null })} placeholder="y 0-1" />
                  </div>
                )}
              </div>
            </div>

            <div className="col-span-2 panel p-4">
              <div className="font-semibold mb-3">Output</div>
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <label className="text-sm cursor-pointer">1080p × 1920</label>
                  <input type="radio" checked={settings.width === 1080} onChange={() => setSettings({ ...settings, width: 1080, height: 1920 })} />
                </div>
                <div className="flex items-center gap-2">
                  <label className="text-sm cursor-pointer">720p × 1280</label>
                  <input type="radio" checked={settings.width === 720} onChange={() => setSettings({ ...settings, width: 720, height: 1280 })} />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-sm">{settings.fps} fps · adjust in Typography &amp; motion</span>
                </div>
              </div>
            </div>

            <div className="col-span-2 panel p-4">
              <div className="space-y-2 mb-5">
                <h3>Narration</h3>
                <textarea className="bg-secondary p-2 w-full" placeholder="Script or opening hook" value={voice.text} onChange={e=>setVoice({...voice,text:e.target.value})}/>
                <select className="bg-secondary w-full" value={voice.online?voice.voice:"local"} onChange={e=>setVoice({...voice,online:e.target.value!=="local",voice:e.target.value==="local"?"":e.target.value})}>
                  <option value="local">Windows · offline</option>
                  {["en-US-AriaNeural","en-IN-NeerjaNeural","hi-IN-SwaraNeural","hi-IN-MadhurNeural"].map(v=><option key={v} value={v}>Edge · {v}</option>)}
                </select>
                {voice.online&&<p className="text-xs">Preview sends your script to Microsoft Edge speech.</p>}
                {(["rate","volume","pitch"] as const).map(k=>k==="pitch"&&!voice.online?null:<label key={k} className="block">{k} <input type="range" min={k==="volume"?0:-50} max={k==="volume"?100:50} value={voice[k]} onChange={e=>setVoice({...voice,[k]:Number(e.target.value)})}/> {voice[k]}</label>)}
                <Button disabled={!voice.text.trim()||speechStatus==="Generating…"} onClick={previewSpeech}>Generate preview</Button> {speechStatus}
                {sample&&<><audio controls src={"/api/data/projects/"+clip.project_id+"/audio/"+sample}/>
                <label><input type="checkbox" checked={settings.narration===sample} onChange={e=>setSettings({...settings,narration:e.target.checked?sample:null})}/> Mix with original audio</label>
                <label className="block">Start offset (seconds)<Input type="number" min="0" max={clip.duration} value={settings.voiceOffset||0} onChange={e=>setSettings({...settings,voiceOffset:Number(e.target.value)})}/></label></>}
              </div>
              <div className="font-semibold mb-3">Render</div>
              <div className="space-y-2">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <input type="checkbox" checked={settings.burn_captions ?? true} onChange={(e) => setSettings({ ...settings, burn_captions: e.target.checked })} />
                  Burn captions into video
                </label>
                <Button className="w-full" onClick={()=>saveAndRender().catch(e=>setStatus(String(e)))}>
                  {status || "Render updated clip"}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
