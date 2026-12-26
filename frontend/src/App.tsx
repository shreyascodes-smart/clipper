import { useEffect, useState } from "react";
import { Routes, Route, NavLink, useLocation } from "react-router-dom";
import {
  LayoutDashboard, Film, Layers, Settings as SettingsIcon, Upload, ShieldAlert,
  Scissors, Search, Cpu, Sun, Moon, PanelsTopLeft,
} from "lucide-react";
import { api } from "./lib/api";
import { Badge } from "./components/ui";
import NewProjectPage from "./pages/NewProject";
import AnalysisPage from "./pages/Analysis";
import RankedMomentsPage from "./pages/RankedMoments";
import ClipGenerationPage from "./pages/ClipGeneration";
import ClipEditorPage from "./pages/ClipEditor";
import Studio from "./pages/Studio";
import ExportCenterPage from "./pages/ExportCenter";
import ProjectLibraryPage from "./pages/ProjectLibrary";
import SettingsPageCmp from "./pages/SettingsPage";
import ProviderDashboardPage from "./pages/ProviderDashboard";
import DashboardPage from "./pages/Dashboard";

const nav: { path: string; label: string; icon: any }[] = [
  { path: "/", label: "Dashboard", icon: LayoutDashboard },
  { path: "/new", label: "New Project", icon: Upload },
  { path: "/library", label: "Project Library", icon: Film },
  { path: "/export", label: "Export Center", icon: Layers },
  { path: "/settings", label: "Settings", icon: SettingsIcon },
  { path: "/settings/providers", label: "AI Providers & Usage", icon: ShieldAlert },
];

export default function App() {
  const [glass,setGlass]=useState(()=>localStorage.getItem("clipper.ui")!=="classic");
  useEffect(()=>{
    document.documentElement.dataset.ui=glass?"glass":"classic";
    localStorage.setItem("clipper.ui",glass?"glass":"classic");
  },[glass]);
  const [theme,setTheme]=useState(()=>localStorage.getItem("clipper.theme")||"dark");
  useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem("clipper.theme",theme)},[theme]);
  const location = useLocation();
  const isEditor = location.pathname.includes("/editor");
  const [activeJobs, setActiveJobs] = useState(0);

  useEffect(() => {
    let stopped=false;
    let t: any;
    const poll = async () => {
      try {
        const jobs = await api.listJobs();
        const active = jobs.filter((j) => !["COMPLETED", "FAILED", "CANCELLED"].includes(j.status));
        setActiveJobs(active.length);
      } catch { /* ignore */ }
      if(!stopped)t = setTimeout(poll, 4000);
    };
    poll();
    return () => {stopped=true;clearTimeout(t)};
  }, []);

  if (isEditor) {
    return (
      <Routes>
        <Route path="/clips/:id/editor" element={<Studio />} />
        <Route path="/clips/:id/editor/automatic" element={<ClipEditorPage />} />
      </Routes>
    );
  }

  return (
    <div className="workspace flex h-screen bg-[hsl(var(--background))]">
      <nav aria-label="Workspace" className="w-[248px] shrink-0 border-r border-[hsl(var(--border))] flex flex-col bg-[hsl(var(--surface))]">
        <div className="h-14 px-4 flex items-center gap-2.5 border-b border-[hsl(var(--border))]">
          <div className="w-7 h-7 rounded-[8px] bg-[hsl(var(--primary))] flex items-center justify-center text-white">
            <Scissors className="w-4 h-4" />
          </div>
          <span className="font-semibold tracking-tight text-[14px]">Clippers</span>
          <span className="badge-neutral ml-auto">v0.2</span>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
          <div className="px-2 pt-2 pb-1 stat-label">Workspace</div>
          {nav.map((p) => (
            <NavLink key={p.path} to={p.path} end={glass || p.path === "/"} className={({ isActive }) => `nav-item ${isActive ? "active" : ""}`}>
              <p.icon className="w-4 h-4" />
              {p.label}
            </NavLink>
          ))}
        </div>
        <div className="p-3 border-t border-[hsl(var(--border))]">
          <div className="surface-2 p-3 flex items-center gap-2.5">
            <Cpu className="w-4 h-4 text-[hsl(var(--success))]" />
            <div className="min-w-0">
              <div className="text-[12px] font-medium truncate">Local engine</div>
              <div className="text-[11px] subtle">{activeJobs > 0 ? `${activeJobs} job${activeJobs > 1 ? "s" : ""} running` : "Idle"}</div>
            </div>
          </div>
        </div>
      </nav>

      <div className="flex-1 flex flex-col overflow-hidden">
        <header className="h-14 shrink-0 border-b border-[hsl(var(--border))] flex items-center gap-3 px-5 bg-[hsl(var(--surface)/0.6)]">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 absolute left-2.5 top-1/2 -translate-y-1/2 subtle" />
            <form action="/library" role="search"><input name="q" type="search" className="input pl-8" aria-label="Search projects" placeholder={glass?"Search projects…":"Search projects and press Enter"} /></form>
          </div>
          <div className="ml-auto flex items-center gap-2">
            {activeJobs > 0 && <Badge tone="accent"><span className="w-1.5 h-1.5 rounded-full bg-[hsl(var(--primary))] animate-pulse" /> Processing {activeJobs}</Badge>}

          </div>
          <button className="btn btn-outline switch-ui" onClick={()=>setGlass(!glass)} title={glass?"Restore the previous interface":"Use the glass interface"}><PanelsTopLeft size={16}/>{glass?"Classic UI":"Glass UI"}</button>
          <button className="btn btn-outline switch-theme" aria-label={theme==="dark"?"Light mode":"Dark mode"} onClick={()=>setTheme(theme==="dark"?"light":"dark")}>{glass&&(theme==="dark"?<Sun size={16}/>:<Moon size={16}/>)}<span>{theme==="dark"?"Light mode":"Dark mode"}</span></button>
        </header>
        <main className="canvas flex-1 overflow-y-auto">
          <Routes>
            <Route path="/" element={<DashboardPage glass={glass} />} />
            <Route path="/new" element={<NewProjectPage />} />
            <Route path="/projects/:id/analysis" element={<AnalysisPage />} />
            <Route path="/projects/:id/candidates" element={<RankedMomentsPage />} />
            <Route path="/projects/:id/generate" element={<ClipGenerationPage />} />
            <Route path="/export" element={<ExportCenterPage />} />
            <Route path="/library" element={<ProjectLibraryPage />} />
            <Route path="/settings" element={<SettingsPageCmp />} />
            <Route path="/settings/providers" element={<ProviderDashboardPage />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 mb-5">
      <div>
        <h1 className="text-[20px] font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-0.5 text-[13px] subtle">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}
