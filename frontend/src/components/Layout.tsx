import React from "react";
import {
  BarChart3,
  CalendarClock,
  Captions,
  FileVideo,
  Film,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Scissors,
  Settings,
  Sun,
  TrendingUp,
  UploadCloud,
  WifiOff,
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
  isOnline?: boolean;
  mobileDrawerOpen: boolean;
  setMobileDrawerOpen: (open: boolean) => void;
  children: React.ReactNode;
}> = ({
  activePage,
  onNavigate,
  activeJobsCount = 0,
  isOnline = true,
  mobileDrawerOpen,
  setMobileDrawerOpen,
  children,
}) => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();

  const handleNav = (id: NavPage) => {
    onNavigate(id);
    setMobileDrawerOpen(false);
  };

  const currentItem = NAV_ITEMS.find((n) => n.id === activePage) || NAV_ITEMS[0];

  const renderSidebar = (idPrefix: string) => (
    <div className="flex h-full flex-col safe-pt safe-pb">
      <div className="flex items-center gap-2.5 px-5 py-5">
        <div className="h-8 w-8 rounded-xl bg-accent flex items-center justify-center text-white shrink-0">
          <Film className="h-4 w-4" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-semibold tracking-tight text-ink truncate">ViralClip AI</div>
          <div className="text-[11px] text-faint truncate">Shorts Studio</div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 space-y-0.5" aria-label={`${idPrefix} navigation`}>
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = item.id === activePage;
          return (
            <button
              key={item.id}
              id={`${idPrefix}-nav-${item.id}`}
              onClick={() => handleNav(item.id)}
              className={`w-full flex items-center justify-between gap-2.5 rounded-xl px-3 py-2.5 min-h-[42px] text-[13px] font-medium transition-all duration-150 ${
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
            onClick={() => void logout()}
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
    <div className="min-h-screen bg-canvas text-ink flex overflow-x-hidden">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-60 shrink-0 border-r border-hairline bg-surface/85 backdrop-blur-xl fixed inset-y-0 left-0 z-30">
        {renderSidebar("desktop")}
      </aside>

      {/* Mobile Slide-Out Drawer */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/45 backdrop-blur-sm" onClick={() => setMobileDrawerOpen(false)} />
          <aside className="relative z-10 w-72 max-w-[84vw] bg-surface h-full border-r border-hairline shadow-elevated">
            <button
              onClick={() => setMobileDrawerOpen(false)}
              aria-label="Close navigation menu"
              className="absolute top-4 right-3 rounded-lg p-2 text-muted hover:bg-subtle safe-pt"
            >
              <X className="h-4 w-4" />
            </button>
            {renderSidebar("mobile")}
          </aside>
        </div>
      )}

      {/* Main Content Shell */}
      <div className="flex-1 lg:pl-60 flex flex-col min-w-0 max-w-full">
        <header className="sticky top-0 z-20 safe-pt border-b border-hairline bg-canvas/85 backdrop-blur-xl">
          <div className="flex h-14 items-center justify-between gap-3 px-4 sm:px-6">
            <div className="flex items-center gap-3 min-w-0">
              <button
                onClick={() => setMobileDrawerOpen(true)}
                aria-label="Open navigation menu"
                className="lg:hidden rounded-xl border border-hairline bg-surface p-2 text-ink min-h-[38px] min-w-[38px] flex items-center justify-center"
              >
                <Menu className="h-4 w-4" />
              </button>
              <div className="text-sm font-semibold text-ink truncate">{currentItem.label}</div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {activeJobsCount > 0 && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent tabular-nums">
                  <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulse" />
                  {activeJobsCount}
                </span>
              )}
              <button
                onClick={toggleTheme}
                className="lg:hidden rounded-xl border border-hairline bg-surface p-2 text-muted hover:text-ink min-h-[38px] min-w-[38px] flex items-center justify-center"
                aria-label="Toggle theme"
              >
                {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </div>
          </div>
          {!isOnline && (
            <div className="bg-amber-500/15 border-t border-amber-500/25 px-4 py-2 flex items-center justify-center gap-2 text-xs font-medium text-amber-700 dark:text-amber-300">
              <WifiOff className="h-3.5 w-3.5 shrink-0" />
              <span>You are offline. Changes and uploads will resume when connectivity returns.</span>
            </div>
          )}
        </header>

        <main className="flex-1 px-4 sm:px-6 lg:px-8 py-5 sm:py-6 pb-28 lg:pb-10 max-w-7xl w-full mx-auto min-w-0">
          <div key={activePage} className="animate-view min-w-0">
            {children}
          </div>
        </main>
      </div>

      {/* Mobile Bottom Navigation */}
      <nav
        className="lg:hidden fixed bottom-0 inset-x-0 z-30 border-t border-hairline bg-surface/95 backdrop-blur-xl px-1 pt-1.5 safe-pb flex items-center justify-around"
        aria-label="Mobile quick navigation"
      >
        {[NAV_ITEMS[0], NAV_ITEMS[1], NAV_ITEMS[2], NAV_ITEMS[3], NAV_ITEMS[5]].map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => handleNav(item.id)}
              className={`flex flex-col items-center justify-center gap-0.5 rounded-xl px-2 py-1.5 min-h-[46px] min-w-[56px] text-[10px] font-medium transition-colors ${
                active ? "text-accent" : "text-muted"
              }`}
            >
              <Icon className="h-4 w-4" />
              <span className="truncate">{item.id === "library" ? "Library" : item.label.split(" ")[0]}</span>
            </button>
          );
        })}
      </nav>
    </div>
  );
};
