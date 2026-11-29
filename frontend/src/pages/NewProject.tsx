import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { api } from "../lib/api";
import { Play, FilePlay, Globe } from "lucide-react";

export default function NewProjectPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [created, setCreated] = useState<{ id: string } | null>(null);

  function cleanYouTubeUrl(raw: string): string {
    if (!raw) return "";
    const m = raw.match(/youtu\.be\/([A-Za-z0-9_-]{11})/) || raw.match(/[?&]v=([A-Za-z0-9_-]{11})/) || raw.match(/youtube\.com\/(?:shorts|embed|live)\/([A-Za-z0-9_-]{11})/);
    if (m) return `https://www.youtube.com/watch?v=${m[1]}`;
    return raw.trim();
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("name", name);
      if (url) fd.append("source_url", cleanYouTubeUrl(url));
      if (file) fd.append("file", file);
      const res = await fetch("/api/projects", { method: "POST", body: fd });
      if (!res.ok) throw new Error(await res.text());
      const data = await res.json();
      setCreated(data);
      navigate(`/projects/${data.id}/analysis`);
    } catch (err: any) {
      setError(err.message || "Failed to create project");
      setLoading(false);
    }
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="flex items-center gap-2">
        <Play className="w-6 h-6 text-primary" />
        <h2 className="text-xl font-semibold">New Project</h2>
      </div>
      <p className="text-muted-foreground">Paste a YouTube URL or upload a video file (MP4, MOV, MKV, WebM).</p>
      <form onSubmit={handleSubmit} className="space-y-4 panel p-6">
        <Label>Project name</Label>
        <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Podcast interview — highlights" />
        <div className="space-y-2">
          <Label className="flex items-center gap-2 cursor-pointer">
            <FilePlay className="w-5 h-5" />
            <span>Or paste a YouTube URL</span>
          </Label>
          <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://youtube.com/watch?v=..." />
        </div>
        <div className="space-y-2">
          <Label className="flex items-center gap-2 cursor-pointer">
            <Globe className="w-5 h-5" />
            <span>Or upload a video file</span>
          </Label>
          <input type="file" accept="video/*" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm text-muted-foreground" />
        </div>
        {error && <div className="rounded bg-red-900/20 border border-red-500/30 p-3 text-red-400 text-sm">{error}</div>}
        <Button disabled={loading || !name || (!url && !file)} type="submit" className="w-full">
          {loading ? "Creating project…" : "Create project"}
        </Button>
      </form>
      {created && (
        <div className="rounded bg-green-900/20 border border-green-500/30 p-4 text-green-400">
          Project created. Redirecting to analysis…
        </div>
      )}
    </div>
  );
}
