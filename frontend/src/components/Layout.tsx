import React, { useState } from "react";
import {
  BarChart3,
  CalendarClock,
  Captions,
  Film,
  FileVideo,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Scissors,
  Settings,
  Sun,
  TrendingUp,
  UploadCloud,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../lib/theme";
import type { NavPage } from "../types/api";

export const NAV_ITEMS: { id: NavPage; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "discover", label: "Discover Trends", icon: TrendingUp },
  { id: "library", label: "Video Library", icon: FileVideo },
  { id: "generator", label: "AI Clip Generator", icon: Scissors },
  { id: "captions", label: "Captions & Editing", icon: Captions },
  { id: "uploads", label: "Upload Manager", icon: UploadCloud },
  { id: "scheduled", label: "Scheduled Videos", icon: CalendarClock },
  { id: "analytics", label: "Analytics", icon: BarChart3 },
  { id: "settings", label: "Settings", icon: Settings },
];

export const Layout: React.FC<{
  activePage: NavPage;
  onNavigate: (page: NavPage) => void;
  activeJobsCount?: number;
  children: React.ReactNode;
}> = ({ activePage, onNavigate, activeJobsCount = 0, children }) => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (id: NavPage) => {
    onNavigate(id);
    setMobileOpen(false);
  };

  const currentItem = NAV_ITEMS.find((n) => n.id === activePage) || NAV_ITEMS[0];

  const SidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-5 py-5">
        <div className="h-8 w-8 rounded-xl bg-accent flex items-center justify-center text-white shrink-0">
          <Film className="h-4 w-4" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-semibold tracking-tight text-ink truncate">ViralClip AI</div>
          <div className="text-[11px] text-faint truncate">Shorts Studio</div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 space-y-0.5" aria-label="Main navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = item.id === activePage;
          return (
            <button
              key={item.id}
              id={`nav-${item.id}`}
              onClick={() => handleNav(item.id)}
              className={`w-full flex items-center justify-between gap-2.5 rounded-xl px-3 py-2.5 text-[13px] font-medium transition-all duration-150 ${
                active
                  ? "bg-accent-soft text-accent"
                  : "text-muted hover:bg-subtle hover:text-ink"
              }`}
            >
              <span className="flex items-center gap-2.5 min-w-0">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </span>
              {item.id === "library" && activeJobsCount > 0 && (
                <span className="rounded-full bg-accent px-1.5 py-0.5 text-[10px] font-semibold text-white tabular-nums">
                  {activeJobsCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="border-t border-hairline p-4 space-y-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="h-8 w-8 rounded-full bg-subtle border border-hairline flex items-center justify-center text-xs font-semibold text-ink shrink-0">
            {(user?.full_name || user?.email || "C").charAt(0).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-medium text-ink truncate">{user?.full_name}</div>
            <div className="text-[11px] text-faint truncate">{user?.email}</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={toggleTheme}
            className="btn-secondary !py-2 flex-1 text-xs"
            aria-label="Toggle theme"
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            <span>{theme === "dark" ? "Light" : "Dark"}</span>
          </button>
          <button
            onClick={logout}
            className="btn-secondary !py-2 !px-3 text-xs"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-canvas text-ink flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-60 shrink-0 border-r border-hairline bg-surface/80 backdrop-blur-xl fixed inset-y-0 left-0 z-30">
        {SidebarContent}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/45 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-64 max-w-[82vw] bg-surface h-full border-r border-hairline shadow-elevated">
            <button
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="absolute top-4 right-3 rounded-lg p-1.5 text-muted hover:bg-subtle"
            >
              <X className="h-4 w-4" />
            </button>
            {SidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex-1 lg:pl-60 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between gap-3 border-b border-hairline bg-canvas/80 backdrop-blur-xl px-4 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden rounded-xl border border-hairline bg-surface p-2 text-ink"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="text-sm font-semibold text-ink truncate">{currentItem.label}</div>
          </div>

          <div className="flex items-center gap-2">
            {activeJobsCount > 0 && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent tabular-nums">
                <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulse" />
                {activeJobsCount} processing
              </span>
            )}
            <button
              onClick={toggleTheme}
              className="lg:hidden rounded-xl border border-hairline bg-surface p-2 text-muted hover:text-ink"
              aria-label="Toggle theme"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-6 pb-24 lg:pb-10 max-w-7xl w-full mx-auto">
          <div key={activePage} className="animate-view">
            {children}
          </div>
        </main>
      </div>

      {/* Mobile Bottom Quick Navigation */}
      <nav
        className="lg:hidden fixed bottom-0 inset-x-0 z-30 border-t border-hairline bg-surface/90 backdrop-blur-xl px-2 py-1.5 flex items-center justify-around"
        aria-label="Mobile quick navigation"
      >
        {[NAV_ITEMS[0], NAV_ITEMS[1], NAV_ITEMS[2], NAV_ITEMS[3], NAV_ITEMS[5]].map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => handleNav(item.id)}
              className={`flex flex-col items-center gap-0.5 rounded-xl px-3 py-1.5 text-[10px] font-medium transition-colors ${
                active ? "text-accent" : "text-muted"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label.split(" ")[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
};
