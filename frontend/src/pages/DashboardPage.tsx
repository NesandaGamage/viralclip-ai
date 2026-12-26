import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Eye,
  Film,
  FileVideo,
  RefreshCw,
  Scissors,
  TrendingUp,
  UploadCloud,
} from "lucide-react";
import { api } from "../lib/api";
import { formatNumber, formatRelativeDate } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type { DashboardSummary, NavPage } from "../types/api";
import { EmptyState, StatCard, StatusPill } from "../components/ui";

const WORKFLOW_STEPS: { key: string; label: string; desc: string; page: NavPage }[] = [
  { key: "discover", label: "Discover", desc: "7-day trends", page: "discover" },
  { key: "analyse", label: "Analyse", desc: "Whisper + AI", page: "library" },
  { key: "select", label: "Select", desc: "Authorised media", page: "library" },
  { key: "generate", label: "Generate", desc: "9:16 extraction", page: "generator" },
  { key: "caption", label: "Caption", desc: "Animated sync", page: "captions" },
  { key: "optimise", label: "Optimise", desc: "Title & SEO", page: "uploads" },
  { key: "preview", label: "Preview", desc: "Review render", page: "uploads" },
  { key: "publish", label: "Publish", desc: "Direct upload", page: "scheduled" },
  { key: "track", label: "Analyse", desc: "Live feedback", page: "analytics" },
];

export const DashboardPage: React.FC<{ onNavigate: (page: NavPage) => void }> = ({ onNavigate }) => {
  const { config, user } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.get<DashboardSummary>("/api/dashboard/summary");
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, [load]);

  return (
    <div className="space-y-7">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Welcome back, {user?.full_name?.split(" ")[0] || "Creator"}
          </h1>
          <p className="mt-1 text-sm text-muted">
            Live studio overview powered directly by your workspace database. Zero simulated statistics.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={load} className="btn-secondary !px-3.5" disabled={loading}>
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
          <button onClick={() => onNavigate("library")} className="btn-primary">
            <FileVideo className="h-4 w-4" />
            <span>Upload Video</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/25 bg-red-500/10 px-4 py-3 text-sm text-red-600 dark:text-red-400">
          {error}
        </div>
      )}

      {/* 6 Required Mobile & Studio Dashboard KPI Widgets */}
      <div className="grid grid-cols-2 lg:grid-cols-3 gap-3 sm:gap-4">
        <StatCard
          label="Discovered This Week"
          value={summary ? formatNumber(summary.videos_discovered_this_week) : "—"}
          hint="Trending videos tracked in last 7 days"
          icon={<TrendingUp className="h-4 w-4" />}
        />
        <StatCard
          label="Viral Opportunities"
          value={summary ? formatNumber(summary.viral_opportunities) : "—"}
          hint="Discovered videos scoring ≥ 70/100"
          icon={<Activity className="h-4 w-4" />}
        />
        <StatCard
          label="Clips Generated"
          value={summary ? formatNumber(summary.clips_generated) : "—"}
          hint={`${summary ? formatNumber(summary.videos_analyzed) : "0"} source video(s) analysed`}
          icon={<Scissors className="h-4 w-4" />}
        />
        <StatCard
          label="Awaiting Approval"
          value={summary ? formatNumber(summary.clips_awaiting_approval) : "—"}
          hint="Candidate clips pending review"
          icon={<CheckCircle2 className="h-4 w-4" />}
        />
        <StatCard
          label="Uploaded Shorts"
          value={summary ? formatNumber(summary.shorts_uploaded) : "—"}
          hint={
            summary?.scheduled_uploads
              ? `${summary.scheduled_uploads} scheduled • ${summary.upload_success_rate.toFixed(0)}% rate`
              : `${summary ? summary.upload_success_rate.toFixed(1) : "0.0"}% success rate`
          }
          icon={<UploadCloud className="h-4 w-4" />}
        />
        <StatCard
          label="Total Views"
          value={summary ? formatNumber(summary.total_views_on_shorts) : "—"}
          hint="Synced from YouTube Data API v3"
          icon={<Eye className="h-4 w-4" />}
        />
      </div>

      {/* 9-Step AI Automation Workflow */}
      <section className="card p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink">9-Step Automation Pipeline</h2>
            <p className="text-xs text-muted mt-0.5">
              Select any stage to jump straight into that part of your workflow.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-9 gap-2.5">
          {WORKFLOW_STEPS.map((step, idx) => {
            const count = summary?.workflow_counts?.[step.key] ?? 0;
            return (
              <button
                key={`${step.key}-${idx}`}
                onClick={() => onNavigate(step.page)}
                className="group rounded-xl border border-hairline bg-elevated p-3 text-left hover:border-accent/40 hover:bg-accent-soft/40 transition-all"
              >
                <div className="flex items-center justify-between text-[11px] font-medium text-faint">
                  <span>0{idx + 1}</span>
                  <span className="tabular-nums text-ink font-semibold">{count}</span>
                </div>
                <div className="mt-2 text-xs font-semibold text-ink group-hover:text-accent transition-colors">
                  {step.label}
                </div>
                <div className="text-[10px] text-faint truncate">{step.desc}</div>
              </button>
            );
          })}
        </div>
      </section>

      <div className="grid lg:grid-cols-3 gap-6">
        {/* Recent Activity Feed */}
        <section className="lg:col-span-2 card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-ink flex items-center gap-2">
              <Activity className="h-4 w-4 text-accent" />
              Recent Activity
            </h2>
            <span className="text-xs text-faint">
              {summary?.recent_activity.length || 0} events
            </span>
          </div>

          {!summary || summary.recent_activity.length === 0 ? (
            <EmptyState
              icon={<Film className="h-5 w-5" />}
              title="No activity yet"
              description="Upload an authorised video or run a weekly trend search to populate real processing events."
              action={
                <button onClick={() => onNavigate("library")} className="btn-primary">
                  Go to Video Library <ArrowRight className="h-4 w-4" />
                </button>
              }
            />
          ) : (
            <div className="divide-y divide-hairline">
              {summary.recent_activity.slice(0, 12).map((act) => (
                <div key={act.id} className="py-3 flex items-start justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusPill status={act.level} />
                      <span className="text-[11px] font-mono text-faint">{act.action}</span>
                    </div>
                    <p className="text-sm text-ink leading-snug">{act.message}</p>
                  </div>
                  <span className="text-[11px] text-faint shrink-0 tabular-nums">
                    {formatRelativeDate(act.created_at)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* System Readiness Checklist */}
        <section className="card p-6 space-y-4">
          <div>
            <h2 className="text-base font-semibold text-ink">Engine Readiness</h2>
            <p className="text-xs text-muted mt-0.5">Live server capabilities and credentials.</p>
          </div>
          <div className="space-y-2.5 text-xs">
            {[
              { label: "FFmpeg 9:16 Video Engine", ok: !!config?.media.ffmpeg_available, detail: config?.media.ffmpeg_available ? "Installed" : "Missing" },
              { label: "OpenCV Subject Tracking", ok: !!config?.media.opencv_available, detail: config?.media.opencv_version || "Missing" },
              { label: "Whisper Transcription", ok: config?.ai.whisper.active_engine !== "none", detail: config?.ai.whisper.active_engine || "Checking" },
              { label: "AI Moment Analyzer", ok: true, detail: config?.ai.analysis_engine || "rule_based_nlp" },
              { label: "YouTube Trend Discovery API", ok: !!config?.youtube.discovery_api_configured, detail: config?.youtube.discovery_api_configured ? "Configured" : "Needs API key" },
              { label: "YouTube OAuth 2.0 Upload", ok: !!config?.youtube.oauth_configured, detail: config?.youtube.oauth_configured ? "Configured" : "Needs OAuth creds" },
            ].map((item) => (
              <div key={item.label} className="flex items-center justify-between gap-2 rounded-xl border border-hairline bg-elevated px-3 py-2.5">
                <div className="flex items-center gap-2 min-w-0">
                  <CheckCircle2 className={`h-3.5 w-3.5 shrink-0 ${item.ok ? "text-emerald-500" : "text-amber-500"}`} />
                  <span className="font-medium text-ink truncate">{item.label}</span>
                </div>
                <span className="text-[11px] text-faint shrink-0">{item.detail}</span>
              </div>
            ))}
          </div>
          <button onClick={() => onNavigate("settings")} className="btn-secondary w-full text-xs">
            Configure Credentials & OAuth
          </button>
        </section>
      </div>
    </div>
  );
};
