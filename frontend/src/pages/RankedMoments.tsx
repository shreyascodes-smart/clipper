import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, Candidate } from "../lib/api";
import { Button } from "../components/ui/button";
import { ThumbsUp, ThumbsDown, Clock, Play, RefreshCw } from "lucide-react";
import { cn } from "../components/ui/button";

export default function RankedMomentsPage() {
  const { id } = useParams();
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    let t: any;
    const load = async () => {
      const rows = await api.listCandidates(id!);
      setCandidates(rows);
      setLoading(false);
      t = setTimeout(load, 3000);
    };
    load();
    return () => clearTimeout(t);
  }, [id]);

  const toggle = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id); else next.add(id);
    setSelectedIds(next);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold">Ranked Moments</h2>
          <p className="text-muted-foreground">Review and select the clips to generate.</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setSelectedIds(new Set(candidates.map((c) => c.id)))} disabled={loading} size="sm">Select all</Button>
          <Button onClick={() => setSelectedIds(new Set())} variant="outline" size="sm" disabled={loading}>Clear</Button>
          <Button onClick={() => window.location.reload()} variant="outline" size="sm" disabled={loading}>
            <RefreshCw className="w-4 h-4 mr-2" /> Recalculate
          </Button>
        </div>
      </div>

      {loading && <div className="text-muted-foreground">Loading candidates…</div>}

      <div className="grid gap-4">
        {candidates.map((c) => (
          <div key={c.id} className="panel p-4 hover:border-primary/50 transition border">
            <div className="flex items-start justify-between gap-3">
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold bg-primary/10 text-primary px-2 py-0.5 rounded">#{c.rank}</span>
                  <span className="text-xs font-mono text-muted-foreground">{c.start_time.toFixed(1)}s → {c.end_time.toFixed(1)}s</span>
                  <span className="ml-auto font-mono text-sm">{c.score.toFixed(0)}/100</span>
                </div>
                <div className="font-semibold">{c.title}</div>
                {c.hook && <div className="text-sm text-muted-foreground italic">“{c.hook}”</div>}
                <div className="text-xs text-muted-foreground mt-2">{c.topic || "General"} • {c.tone || ""}</div>
              </div>
              <div className="flex items-end gap-2">
                <div className="flex flex-col gap-1">
                  <Button
                    size="sm"
                    variant={selectedIds.has(c.id) ? "default" : "outline"}
                    onClick={() => toggle(c.id)}
                  >
                    {selectedIds.has(c.id) ? "Selected" : "Select"}
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => api.updateCandidate(id!, c.id, { rejected: true })}>
                    <ThumbsDown className="w-3 h-3 mr-1" /> Reject
                  </Button>
                </div>
              </div>
            </div>
            <div className="mt-3 rounded bg-muted/20 p-3 text-xs text-muted-foreground max-h-32 overflow-y-auto">
              {c.transcript_excerpt}
            </div>
            <div className="mt-2 flex gap-1">
              <Button size="sm" variant="outline" onClick={() => api.updateCandidate(id!, c.id, { start_time: Math.max(0, c.start_time - 2), end_time: c.end_time + 2 })}>
                <Clock className="w-3 h-3" /> ±2s
              </Button>
              <Button size="sm" variant="ghost" onClick={() => toggle(c.id)}>
                <Play className="w-3 h-3" />
              </Button>
            </div>
          </div>
        ))}
      </div>

      {selectedIds.size > 0 && (
        <div className="panel p-4 border-primary/50 bg-primary/5">
          <div className="font-semibold mb-2">{selectedIds.size} clip(s) selected</div>
          <Button onClick={() => (selectedIds.size ? navigateGenerate(id!, Array.from(selectedIds)) : null)} className="w-full">
            Generate {selectedIds.size} clip(s)
          </Button>
        </div>
      )}
    </div>
  );
}

function navigateGenerate(projectId: string, ids: string[]) {
  (window as any).location.href = `/projects/${projectId}/generate?cands=${ids.join(",")}`;
}
