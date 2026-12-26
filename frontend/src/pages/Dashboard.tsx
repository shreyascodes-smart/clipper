import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Upload, Film, Sparkles, HardDrive, Activity, Layers } from "lucide-react";
import { api } from "../lib/api";
import { PageHeader } from "../App";
import WorkspaceHome from "./WorkspaceHome";
import { Card, CardHeader, CardTitle, CardBody, Badge, Progress, Empty, Meter } from "../components/ui";

function timeAgo(iso: string) {
  const d = (Date.now() - new Date(iso).getTime()) / 1000;
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.floor(d / 60)}m ago`;
  if (d < 86400) return `${Math.floor(d / 3600)}h ago`;
  return `${Math.floor(d / 86400)}d ago`;
}

export default function DashboardPage({glass}:{glass:boolean}) {
  const [failed,setFailed]=useState(false);
  const [projects, setProjects] = useState<any[]>([]);
  const [clips, setClips] = useState<any[]>([]);
  const [sys, setSys] = useState<any>(null);
  const [providers, setProviders] = useState<any>(null);

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const [p, c, s, pr] = await Promise.all([api.listProjects(), api.listClips(), api.systemStatus(), api.providers()]);
        if (!alive) return;
        setProjects(p); setClips(c); setSys(s); setProviders(pr); setFailed(false);
      } catch { if(alive)setFailed(true) }
    };
    load();
    const t = setInterval(load, 6000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  const activeJobs = (sys?.recent_jobs || []).filter((j: any) => !["COMPLETED", "FAILED", "CANCELLED"].includes(j.status));
  const rendered = clips.filter((c) => c.status === "rendered");
  const gpu = sys?.gpu?.[0];
  if(glass) return <WorkspaceHome {...{projects,clips,sys,providers,failed}}/>
  const statusTone = (s: string) => (s === "analyzed" || s === "rendered" ? "success" : s === "failed" ? "danger" : s === "ingested" ? "accent" : "neutral") as any;

  return (
    <div className="p-6 max-w-[1400px]">
      <PageHeader title="Dashboard" subtitle="Overview of your clipping workspace"
        actions={<Link to="/new" className="btn btn-primary"><Upload className="w-4 h-4" /> New Project</Link>} />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-5">
        <Link to="/new" className="surface p-4 flex items-center gap-3 hover:border-[hsl(var(--border-strong))] transition">
          <div className="w-9 h-9 rounded-[8px] bg-[hsl(var(--primary)/0.14)] text-[hsl(var(--primary))] flex items-center justify-center"><Upload className="w-4 h-4" /></div>
          <div><div className="text-[13px] font-medium">Import video</div><div className="text-[11px] subtle">YouTube URL or file</div></div>
        </Link>
        <Link to="/library" className="surface p-4 flex items-center gap-3 hover:border-[hsl(var(--border-strong))] transition">
          <div className="w-9 h-9 rounded-[8px] bg-[hsl(var(--surface-3))] flex items-center justify-center"><Film className="w-4 h-4" /></div>
          <div><div className="text-[13px] font-medium">Project library</div><div className="text-[11px] subtle">{projects.length} project{projects.length === 1 ? "" : "s"}</div></div>
        </Link>
        <Link to="/export" className="surface p-4 flex items-center gap-3 hover:border-[hsl(var(--border-strong))] transition">
          <div className="w-9 h-9 rounded-[8px] bg-[hsl(var(--surface-3))] flex items-center justify-center"><Layers className="w-4 h-4" /></div>
          <div><div className="text-[13px] font-medium">Export center</div><div className="text-[11px] subtle">{rendered.length} clip{rendered.length === 1 ? "" : "s"} ready</div></div>
        </Link>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Card className="p-4"><div className="stat-label">Projects</div><div className="stat-value mt-1">{projects.length}</div></Card>
            <Card className="p-4"><div className="stat-label">Clips</div><div className="stat-value mt-1">{clips.length}</div></Card>
            <Card className="p-4"><div className="stat-label">Rendered</div><div className="stat-value mt-1 text-[hsl(var(--success))]">{rendered.length}</div></Card>
            <Card className="p-4"><div className="stat-label">Active jobs</div><div className="stat-value mt-1">{activeJobs.length}</div></Card>
          </div>
          <Card>
            <CardHeader><CardTitle>Processing queue</CardTitle><Badge tone={activeJobs.length ? "accent" : "neutral"}>{activeJobs.length ? "Active" : "Idle"}</Badge></CardHeader>
            <CardBody>
              {(!sys?.recent_jobs || sys.recent_jobs.length === 0) ? (
                <Empty icon={<Activity className="w-6 h-6" />} title="No recent activity" hint="Jobs appear here when you import or render." />
              ) : (
                <div className="space-y-2.5">
                  {sys.recent_jobs.map((j: any) => (
                    <div key={j.id} className="flex items-center gap-3">
                      <div className="w-20 shrink-0">
                        <Badge tone={j.status === "COMPLETED" ? "success" : j.status === "FAILED" ? "danger" : j.status === "CANCELLED" ? "neutral" : "accent"}>{j.status}</Badge>
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between mb-1">
                          <span className="text-[12px] font-medium truncate">{j.type} · {j.message || (j.project_id || "").slice(0, 8)}</span>
                          <span className="text-[11px] subtle mono ml-2">{j.progress}%</span>
                        </div>
                        <Progress value={j.progress} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardBody>
          </Card>
<Card>
            <CardHeader><CardTitle>Recent projects</CardTitle><Link to="/library" className="text-[12px] text-[hsl(var(--primary))] hover:underline">View all</Link></CardHeader>
            <CardBody>
              {projects.length === 0 ? (
                <Empty icon={<Film className="w-6 h-6" />} title="No projects yet" hint="Import a video to create your first project." action={<Link to="/new" className="btn btn-primary">Import video</Link>} />
              ) : (
                <div className="divide-y divide-[hsl(var(--border))]">
                  {projects.slice(0, 6).map((p) => (
                    <Link key={p.id} to={`/projects/${p.id}/analysis`} className="flex items-center gap-3 py-2.5 group">
                      <div className="w-9 h-9 rounded-[7px] bg-[hsl(var(--surface-3))] flex items-center justify-center text-[12px] font-medium">{(p.name || "P")[0]?.toUpperCase()}</div>
                      <div className="min-w-0 flex-1">
                        <div className="text-[13px] font-medium truncate group-hover:text-[hsl(var(--primary))]">{p.name}</div>
                        <div className="text-[11px] subtle truncate">{p.source_url || "Uploaded file"}</div>
                      </div>
                      <Badge tone={statusTone(p.status)}>{p.status}</Badge>
                      <span className="text-[11px] subtle w-16 text-right">{p.created_at ? timeAgo(p.created_at) : ""}</span>
                    </Link>
                  ))}
                </div>
              )}
            </CardBody>
          </Card>
        </div>
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>System</CardTitle><Badge tone="success"><span className="w-1.5 h-1.5 rounded-full bg-[hsl(var(--success))]" /> Online</Badge></CardHeader>
            <CardBody className="space-y-3.5">
              <Meter label="CPU" value={`${sys?.cpu?.used_pct ?? 0}%`} sub={`${sys?.cpu?.cores ?? "?"} cores`} />
              <Meter label="Memory" value={`${sys?.ram?.used_pct ?? 0}%`} sub={`${sys?.ram?.used_gb ?? "?"}/${sys?.ram?.total_gb ?? "?"} GB`} />
              <Meter label="Encoder" value={sys?.encoder || "—"} sub={gpu ? gpu.name.split(" ").slice(-2).join(" ") : "software"} />
              <div className="pt-1">
                <div className="stat-label mb-1.5 flex items-center gap-1.5"><HardDrive className="w-3 h-3" /> Storage</div>
                <div className="flex items-baseline justify-between text-[12px] mb-1"><span className="subtle">Projects footprint</span><span className="mono">{sys?.storage?.projects_footprint_mb ?? 0} MB</span></div>
                <div className="flex items-baseline justify-between text-[12px]"><span className="subtle">Disk free</span><span className="mono">{sys?.storage?.disk_free_gb ?? "?"} GB</span></div>
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardHeader><CardTitle>AI providers</CardTitle><Badge tone={providers?.global_enabled ? "warn" : "neutral"}>{providers?.global_enabled ? "Cloud on" : "₹0 local"}</Badge></CardHeader>
            <CardBody>
              <div className="flex items-center gap-2 mb-3">
                <Sparkles className="w-4 h-4 text-[hsl(var(--primary))]" />
                <span className="text-[12px]">Cloud inference is <strong>{providers?.global_enabled ? "enabled" : "disabled"}</strong>.</span>
              </div>
              <div className="text-[11px] subtle">Transcription, ranking and rendering run on local models by default. Enable providers for optional LLM reasoning.</div>
              <Link to="/settings/providers" className="btn btn-outline w-full mt-3">Manage providers</Link>
            </CardBody>
          </Card>
        </div>
      </div>
    </div>
  );
}
