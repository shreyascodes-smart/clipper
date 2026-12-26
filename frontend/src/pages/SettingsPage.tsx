import { useState } from "react";
import { Button } from "../components/ui/button";

export default function SettingsPageCmp() {
  const [whisperModel, setWhisperModel] = useState(localStorage.getItem("clipper.model")||"");
  const [msg, setMsg] = useState("");

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Settings</h2>
      <div className="panel p-6 space-y-4">
        <div>
          <label htmlFor="model-choice" className="text-sm block mb-1">Whisper model</label>
          <select id="model-choice"
            value={whisperModel}
            onChange={(e) => setWhisperModel(e.target.value)}
            className="border border-input rounded px-2 py-1 bg-background w-40"
          >
            <option value="">Backend default</option>
            <option>tiny</option>
            <option>base</option>
            <option>small</option>
            <option>medium</option>
          </select>
        </div>
        {msg && <div className="text-sm text-green-400">{msg}</div>}
        <Button onClick={() => {localStorage.setItem("clipper.model",whisperModel);setMsg("Saved for new projects in this browser.")}}>Save settings</Button>
        <p className="text-xs text-muted-foreground">One render runs at a time to limit memory use. The first use of a new model requires a download.</p>
      </div>
    </div>
  );
}
