import React, { useCallback, useEffect, useRef, useState } from "react";
import { Film } from "lucide-react";
import { useAuth } from "./context/AuthContext";
import { api } from "./lib/api";
import {
  registerAndroidBackHandler,
  sendLocalNotification,
  subscribeNetworkStatus,
} from "./lib/native";
import type { DashboardSummary, NavPage } from "./types/api";
import { AuthScreen } from "./components/AuthScreen";
import { Layout } from "./components/Layout";
import { ToastContainer, type ToastItem } from "./components/ui";
import { DashboardPage } from "./pages/DashboardPage";
import { DiscoverTrendsPage } from "./pages/DiscoverTrendsPage";
import { VideoLibraryPage } from "./pages/VideoLibraryPage";
import { ClipGeneratorPage } from "./pages/ClipGeneratorPage";
import { CaptionsEditingPage } from "./pages/CaptionsEditingPage";
import { UploadManagerPage } from "./pages/UploadManagerPage";
import { ScheduledVideosPage } from "./pages/ScheduledVideosPage";
import { AnalyticsPage } from "./pages/AnalyticsPage";
import { SettingsPage } from "./pages/SettingsPage";

const VALID_PAGES: NavPage[] = [
  "dashboard",
  "discover",
  "library",
  "generator",
  "captions",
  "uploads",
  "scheduled",
  "analytics",
  "settings",
];

function initialPage(): NavPage {
  const path = window.location.pathname.replace(/^\//, "").split("/")[0] as NavPage;
  return VALID_PAGES.includes(path) ? path : "dashboard";
}

export const App: React.FC = () => {
  const { user, loading } = useAuth();
  const [page, setPage] = useState<NavPage>(initialPage);
  const [history, setHistory] = useState<NavPage[]>([]);
  const [selectedClipId, setSelectedClipId] = useState("");
  const [activeJobsCount, setActiveJobsCount] = useState(0);
  const prevJobsRef = useRef(0);
  const [isOnline, setIsOnline] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const addToast = useCallback(
    (type: ToastItem["type"], message: string) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
      setTimeout(() => {
        setToasts((prev) => prev.filter((t) => t.id !== id));
      }, 5000);
    },
    []
  );

  const navigate = useCallback(
    (next: NavPage) => {
      setPage((current) => {
        if (current !== next) {
          setHistory((h) => [...h.slice(-12), current]);
        }
        return next;
      });
      try {
        window.history.pushState({}, "", next === "dashboard" ? "/" : `/${next}`);
      } catch {
        // Ignore history API quirks on WebView
      }
    },
    []
  );

  // Android system back button handler
  useEffect(() => {
    let cleanup: (() => void) | undefined;
    void registerAndroidBackHandler(() => {
      if (mobileDrawerOpen) {
        setMobileDrawerOpen(false);
        return true;
      }
      if (history.length > 0) {
        const prev = history[history.length - 1];
        setHistory((h) => h.slice(0, -1));
        setPage(prev);
        return true;
      }
      if (page !== "dashboard") {
        setPage("dashboard");
        return true;
      }
      return false; // Let Android exit app on root Dashboard
    }).then((fn) => {
      cleanup = fn;
    });
    return () => cleanup?.();
  }, [history, mobileDrawerOpen, page]);

  // Network connectivity listener
  useEffect(() => {
    let cleanup: (() => void) | undefined;
    void subscribeNetworkStatus((connected) => {
      setIsOnline(connected);
    }).then((fn) => {
      cleanup = fn;
    });
    return () => cleanup?.();
  }, []);

  useEffect(() => {
    const onPop = () => setPage(initialPage());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    if (!user || !isOnline) return;
    let alive = true;
    const poll = async () => {
      try {
        const s = await api.get<DashboardSummary>("/api/dashboard/summary");
        if (!alive) return;
        const nextCount = s.active_jobs_count || 0;
        if (prevJobsRef.current > 0 && nextCount === 0) {
          void sendLocalNotification(
            "ViralClip AI Processing Complete",
            "Your video analysis, clip render, or upload job has finished."
          );
          addToast("success", "Background processing job finished.");
        }
        prevJobsRef.current = nextCount;
        setActiveJobsCount(nextCount);
      } catch {
        // Ignore transient poll errors
      }
    };
    void poll();
    const id = setInterval(() => void poll(), 10000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [user, isOnline, addToast]);

  if (loading) {
    return (
      <div className="min-h-screen bg-canvas flex flex-col items-center justify-center gap-3 text-muted safe-pt safe-pb">
        <div className="h-12 w-12 rounded-2xl bg-accent flex items-center justify-center text-white animate-pulse">
          <Film className="h-6 w-6" />
        </div>
        <div className="text-xs font-medium">Loading ViralClip AI...</div>
      </div>
    );
  }

  if (!user) {
    return <AuthScreen />;
  }

  return (
    <Layout
      activePage={page}
      onNavigate={navigate}
      activeJobsCount={activeJobsCount}
      isOnline={isOnline}
      mobileDrawerOpen={mobileDrawerOpen}
      setMobileDrawerOpen={setMobileDrawerOpen}
    >
      {page === "dashboard" && <DashboardPage onNavigate={navigate} />}
      {page === "discover" && <DiscoverTrendsPage onToast={addToast} />}
      {page === "library" && <VideoLibraryPage onNavigate={navigate} onToast={addToast} />}
      {page === "generator" && (
        <ClipGeneratorPage
          onNavigate={navigate}
          onSelectClip={setSelectedClipId}
          onToast={addToast}
        />
      )}
      {page === "captions" && (
        <CaptionsEditingPage
          selectedClipId={selectedClipId}
          onSelectClip={setSelectedClipId}
          onNavigate={navigate}
          onToast={addToast}
        />
      )}
      {page === "uploads" && (
        <UploadManagerPage
          selectedClipId={selectedClipId}
          onSelectClip={setSelectedClipId}
          onNavigate={navigate}
          onToast={addToast}
        />
      )}
      {page === "scheduled" && <ScheduledVideosPage onNavigate={navigate} onToast={addToast} />}
      {page === "analytics" && <AnalyticsPage onToast={addToast} />}
      {page === "settings" && <SettingsPage onToast={addToast} />}
      <ToastContainer
        toasts={toasts}
        onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
      />
    </Layout>
  );
};

export default App;
