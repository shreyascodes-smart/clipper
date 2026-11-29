import { Routes, Route, NavLink, useLocation, useNavigate } from "react-router-dom";
import { LayoutDashboard, Film, Play, Edit3, Layers, Settings as SettingsIcon, BarChart3, Upload, ShieldAlert } from "lucide-react";
import NewProjectPage from "./pages/NewProject";
import AnalysisPage from "./pages/Analysis";
import RankedMomentsPage from "./pages/RankedMoments";
import ClipGenerationPage from "./pages/ClipGeneration";
import ClipEditorPage from "./pages/ClipEditor";
import ExportCenterPage from "./pages/ExportCenter";
import ProjectLibraryPage from "./pages/ProjectLibrary";
import SettingsPageCmp from "./pages/SettingsPage";
import ProviderDashboardPage from "./pages/ProviderDashboard";

const pages: { path: string; label: string; icon: any }[] = [
  { path: "/", label: "Dashboard", icon: LayoutDashboard },
  { path: "/new", label: "New Project", icon: Upload },
  { path: "/library", label: "Project Library", icon: Film },
  { path: "/export", label: "Export Center", icon: Layers },
  { path: "/settings", label: "Settings", icon: SettingsIcon },
  { path: "/settings/providers", label: "AI Providers & Usage", icon: ShieldAlert },
];

export default function App() {
  return (
    <div className="flex h-screen">
      <nav className="w-72 border-r border-border flex flex-col">
        <div className="p-5 flex items-center gap-2">
          <div className="w-8 h-8 rounded bg-primary flex items-center justify-center text-primary-foreground font-bold text-sm">C</div>
          <span className="font-semibold tracking-tight">Clippers</span>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {pages.map((p) => (
            <NavLink
              key={p.path}
              to={p.path}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-md text-sm text-muted-foreground transition ${
                  isActive ? "bg-primary text-primary-foreground" : "hover:bg-secondary hover:text-foreground"
                }`
              }
            >
              <p.icon className="w-4 h-4" />
              {p.label}
            </NavLink>
          ))}
        </div>
      </nav>
      <div className="flex-1 flex flex-col overflow-hidden">
        <main className="flex-1 overflow-y-auto bg-background p-6">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/new" element={<NewProject />} />
            <Route path="/projects/:id/analysis" element={<Analysis />} />
            <Route path="/projects/:id/candidates" element={<RankedMoments />} />
            <Route path="/projects/:id/generate" element={<ClipGeneration />} />
            <Route path="/clips/:id/editor" element={<ClipEditor />} />
            <Route path="/export" element={<ExportCenter />} />
            <Route path="/library" element={<ProjectLibrary />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/settings/providers" element={<ProviderDashboard />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

// lazy page placeholders (wired below)
function Dashboard() { return <Page title="Dashboard" subtitle="Recent projects and processing activity"><div className="text-muted-foreground">Projects will appear here after you create your first project.</div></Page>; }
function NewProject() { return <NewProjectPage />; }
function Analysis() { return <AnalysisPage />; }
function RankedMoments() { return <RankedMomentsPage />; }
function ClipGeneration() { return <ClipGenerationPage />; }
function ClipEditor() { return <ClipEditorPage />; }
function ExportCenter() { return <ExportCenterPage />; }
function ProjectLibrary() { return <ProjectLibraryPage />; }
function SettingsPage() { return <SettingsPageCmp />; }
function ProviderDashboard() { return <ProviderDashboardPage />; }

function Page({ children, title, subtitle }: { children: React.ReactNode; title: string; subtitle?: string }) {
  return (
    <div className="space-y-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="text-muted-foreground">{subtitle}</p>}
      </div>
      <div className="border border-border panel p-6">{children}</div>
    </div>
  );
}
