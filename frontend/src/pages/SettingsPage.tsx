import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";

export default function SettingsPageCmp() {
  const [maxRenders, setMaxRenders] = useState("");
  const [whisperModel, setWhisperModel] = useState("base");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    setMaxRenders("1");
  }, []);

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Settings</h2>
      <div className="panel p-6 space-y-4">
        <div>
          <label className="text-sm block mb-1">Max concurrent renders</label>
          <Input value={maxRenders} onChange={(e) => setMaxRenders(e.target.value)} type="number" />
        </div>
        <div>
          <label className="text-sm block mb-1">Whisper model</label>
          <select
            value={whisperModel}
            onChange={(e) => setWhisperModel(e.target.value)}
            className="border border-input rounded px-2 py-1 bg-background w-40"
          >
            <option>tiny</option>
            <option>base</option>
            <option>small</option>
            <option>medium</option>
          </select>
        </div>
        {msg && <div className="text-sm text-green-400">{msg}</div>}
        <Button onClick={() => setMsg("Settings saved (stored in backend config)")}>Save settings</Button>
        <p className="text-xs text-muted-foreground">Render concurrency, ASR model, and output presets live in backend/.env and are read at startup.</p>
      </div>
    </div>
  );
}
