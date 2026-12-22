import React, { useCallback, useEffect, useState } from "react";
import {
  Bookmark,
  ExternalLink,
  Info,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { api } from "../lib/api";
import { formatDuration, formatNumber, formatRelativeDate } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type { DiscoveredVideo, QuotaStatus } from "../types/api";
import { EmptyState, Modal, ProgressBar, ViralScoreBadge } from "../components/ui";

export const DiscoverTrendsPage: React.FC<{
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onToast }) => {
  const { config } = useAuth();
  const [niches, setNiches] = useState<{ id: string; label: string }[]>([]);
  const [selectedNiche, setSelectedNiche] = useState("AUTO DISCOVERY");
  const [queryOverride, setQueryOverride] = useState("");
  const [maxResults, setMaxResults] = useState(12);
  const [minDuration, setMinDuration] = useState(240);
  const [videos, setVideos] = useState<DiscoveredVideo[]>([]);
  const [quota, setQuota] = useState<QuotaStatus | null>(null);
  const [searching, setSearching] = useState(false);
  const [bookmarkedOnly, setBookmarkedOnly] = useState(false);
  const [activeVideo, setActiveVideo] = useState<DiscoveredVideo | null>(null);

  const loadStored = useCallback(async () => {
    try {
      const [nRes, vRes, qRes] = await Promise.all([
        api.get<{ niches: { id: string; label: string }[] }>("/api/discovery/niches"),
        api.get<DiscoveredVideo[]>(`/api/discovery/videos?bookmarked_only=${bookmarkedOnly}`),
        api.get<QuotaStatus>("/api/discovery/quota"),
      ]);
      setNiches(nRes.niches);
      setVideos(vRes);
      setQuota(qRes);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load discovery data.");
    }
  }, [bookmarkedOnly, onToast]);

  useEffect(() => {
    loadStored();
  }, [loadStored]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    setSearching(true);
    try {
      const res = await api.post<{
        videos: DiscoveredVideo[];
        quota_units_consumed: number;
        quota: QuotaStatus;
      }>("/api/discovery/search", {
        niche: selectedNiche,
        max_results: maxResults,
        min_duration_seconds: minDuration,
        query_override: queryOverride.trim() || undefined,
      });
      setVideos(res.videos);
      setQuota(res.quota);
      onToast(
        "success",
        `Found ${res.videos.length} long-form videos from the last 7 days (${res.quota_units_consumed} API units).`
      );
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Discovery search failed.");
    } finally {
      setSearching(false);
    }
  };

  const toggleBookmark = async (video: DiscoveredVideo) => {
    try {
      const updated = await api.post<DiscoveredVideo>(`/api/discovery/videos/${video.id}/bookmark`);
      setVideos((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Bookmark failed.");
    }
  };

  const apiReady = !!config?.youtube.discovery_api_configured;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Discover Trends
          </h1>
          <p className="mt-1 text-sm text-muted">
            Weekly long-form YouTube outlier discovery — prioritizes velocity and engagement relative to channel size.
          </p>
        </div>
        {quota && (
          <div className="card px-4 py-2.5 min-w-[200px]">
            <div className="flex items-center justify-between text-[11px] font-medium">
              <span className="text-muted">Daily API Quota</span>
              <span className="text-ink tabular-nums">
                {quota.used_units.toLocaleString()} / {quota.daily_limit.toLocaleString()}
              </span>
            </div>
            <ProgressBar value={quota.percent_used} className="mt-1.5" />
          </div>
        )}
      </div>

      {!apiReady && (
        <div className="card p-5 border-amber-500/30 bg-amber-500/5 flex flex-col sm:flex-row gap-4">
          <Info className="h-5 w-5 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1 text-xs leading-relaxed">
            <div className="font-semibold text-ink">YouTube Data API v3 Key Required</div>
            <p className="text-muted">
              Set <code className="rounded bg-subtle px-1.5 py-0.5 font-mono">YOUTUBE_API_KEY</code> in your
              backend environment and restart the server to search live 7-day trends. No mock videos are displayed.
            </p>
            <p className="text-faint">
              Google Cloud Console → APIs & Services → Enable <strong>YouTube Data API v3</strong> → Create API Key.
            </p>
          </div>
        </div>
      )}

      {/* Search & Niche Selector */}
      <form onSubmit={handleSearch} className="card p-5 space-y-4">
        <div className="flex flex-wrap gap-2">
          {niches.map((n) => {
            const active = selectedNiche === n.id;
            return (
              <button
                key={n.id}
                type="button"
                onClick={() => setSelectedNiche(n.id)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-medium border transition-all ${
                  active
                    ? "bg-accent text-white border-accent"
                    : "bg-elevated text-muted border-hairline hover:text-ink hover:border-ink/20"
                }`}
              >
                {n.id === "AUTO DISCOVERY" && <Sparkles className="h-3 w-3 inline mr-1 -mt-0.5" />}
                {n.label}
              </button>
            );
          })}
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 items-end">
          <div className="lg:col-span-2">
            <label htmlFor="disc-query" className="label">
              Custom Topic Filter (Optional)
            </label>
            <input
              id="disc-query"
              type="text"
              value={queryOverride}
              onChange={(e) => setQueryOverride(e.target.value)}
              placeholder={`Default query for ${selectedNiche}`}
              className="input"
            />
          </div>
          <div>
            <label htmlFor="disc-dur" className="label">
              Min Duration
            </label>
            <select
              id="disc-dur"
              value={minDuration}
              onChange={(e) => setMinDuration(Number(e.target.value))}
              className="input"
            >
              <option value={240}>4+ minutes</option>
              <option value={480}>8+ minutes</option>
              <option value={900}>15+ minutes</option>
              <option value={1800}>30+ minutes</option>
            </select>
          </div>
          <div className="flex gap-2">
            <select
              aria-label="Max results"
              value={maxResults}
              onChange={(e) => setMaxResults(Number(e.target.value))}
              className="input w-24"
            >
              <option value={8}>8</option>
              <option value={12}>12</option>
              <option value={20}>20</option>
            </select>
            <button type="submit" disabled={searching || !apiReady} className="btn-primary flex-1">
              <Search className="h-4 w-4" />
              <span>{searching ? "Searching..." : "Discover"}</span>
            </button>
          </div>
        </div>
      </form>

      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-ink">
          Ranked Results ({videos.length})
        </h2>
        <button
          type="button"
          onClick={() => setBookmarkedOnly((v) => !v)}
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
            bookmarkedOnly ? "border-accent bg-accent-soft text-accent" : "border-hairline bg-surface text-muted"
          }`}
        >
          <Bookmark className="h-3.5 w-3.5" />
          Bookmarked only
        </button>
      </div>

      {videos.length === 0 ? (
        <EmptyState
          icon={<TrendingUp className="h-5 w-5" />}
          title="No discovered videos yet"
          description={
            apiReady
              ? "Select a niche or AUTO DISCOVERY and run a live 7-day YouTube search."
              : "Configure YOUTUBE_API_KEY in your backend environment to pull real weekly trending videos."
          }
        />
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-5">
          {videos.map((v) => (
            <article key={v.id} className="card overflow-hidden flex flex-col">
              <div className="relative aspect-video bg-subtle">
                {v.thumbnail_url && (
                  <img
                    src={v.thumbnail_url}
                    alt={v.title}
                    className="h-full w-full object-cover"
                    loading="lazy"
                  />
                )}
                <span className="absolute bottom-2 right-2 rounded-md bg-black/75 px-2 py-0.5 text-[11px] font-medium text-white tabular-nums">
                  {formatDuration(v.duration_seconds)}
                </span>
                <div className="absolute top-2.5 left-2.5">
                  <ViralScoreBadge score={v.viral_score} />
                </div>
              </div>

              <div className="p-4 flex-1 flex flex-col gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-ink leading-snug line-clamp-2">
                    {v.title}
                  </h3>
                  <p className="mt-1 text-xs text-muted">
                    {v.channel_title} • {formatRelativeDate(v.published_at)}
                  </p>
                </div>

                {/* Measured Statistics */}
                <div className="grid grid-cols-3 gap-2 rounded-xl bg-elevated border border-hairline p-2.5 text-center">
                  <div>
                    <div className="text-[10px] uppercase text-faint">Views</div>
                    <div className="text-xs font-semibold text-ink tabular-nums">{formatNumber(v.views)}</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase text-faint">Engage</div>
                    <div className="text-xs font-semibold text-ink tabular-nums">{v.engagement_rate.toFixed(1)}%</div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase text-faint">Velocity</div>
                    <div className="text-xs font-semibold text-ink tabular-nums">{formatNumber(v.view_velocity_per_hour)}/h</div>
                  </div>
                </div>

                {/* Measured vs AI Prediction Split */}
                <div className="space-y-1.5 text-[11px]">
                  <div className="flex items-center justify-between text-muted">
                    <span>Measured stats ({v.measured_score_component}/70)</span>
                    <span>AI prediction ({v.ai_prediction_component}/30)</span>
                  </div>
                  <div className="flex h-1.5 overflow-hidden rounded-full bg-subtle">
                    <div
                      className="bg-emerald-500"
                      style={{ width: `${Math.min(70, v.measured_score_component)}%` }}
                    />
                    <div
                      className="bg-accent"
                      style={{ width: `${Math.min(30, v.ai_prediction_component)}%` }}
                    />
                  </div>
                </div>

                <div className="mt-auto pt-2 flex items-center gap-2">
                  <button
                    onClick={() => setActiveVideo(v)}
                    className="btn-secondary !py-2 text-xs flex-1"
                  >
                    Score Breakdown
                  </button>
                  <button
                    onClick={() => toggleBookmark(v)}
                    className={`btn-secondary !p-2 ${v.is_bookmarked ? "text-accent border-accent/30" : ""}`}
                    aria-label="Toggle bookmark"
                  >
                    <Bookmark className="h-4 w-4" fill={v.is_bookmarked ? "currentColor" : "none"} />
                  </button>
                  <a
                    href={v.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn-secondary !p-2"
                    aria-label="Open source video on YouTube"
                  >
                    <ExternalLink className="h-4 w-4" />
                  </a>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}

      {/* Breakdown Modal distinguishing Measured vs AI Predicted */}
      <Modal
        open={!!activeVideo}
        onClose={() => setActiveVideo(null)}
        title={activeVideo?.title || ""}
        subtitle="Measured YouTube metrics separated from AI momentum predictions"
      >
        {activeVideo && (
          <div className="space-y-4 text-sm">
            <div className="flex items-center justify-between rounded-xl bg-elevated border border-hairline p-4">
              <div>
                <div className="text-xs text-muted">Viral Potential Score</div>
                <div className="text-3xl font-semibold text-ink tabular-nums">
                  {activeVideo.viral_score.toFixed(1)} <span className="text-sm text-faint font-normal">/ 100</span>
                </div>
              </div>
              <div className="text-right text-xs text-muted space-y-0.5">
                <div>Outlier vs channel: <strong className="text-ink">{activeVideo.relative_performance_ratio.toFixed(2)}×</strong></div>
                <div>Likes: <strong className="text-ink">{formatNumber(activeVideo.likes)}</strong></div>
                <div>Comments: <strong className="text-ink">{formatNumber(activeVideo.comments)}</strong></div>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl border border-emerald-500/20 bg-emerald-500/5 p-3.5 space-y-1.5">
                <div className="font-semibold text-emerald-700 dark:text-emerald-400">
                  Measured Statistics ({activeVideo.measured_score_component}/70)
                </div>
                {Object.entries(activeVideo.score_breakdown?.measured || {}).map(([k, val]) => (
                  <div key={k} className="flex justify-between text-muted">
                    <span className="capitalize">{k.replace(/_/g, " ")}</span>
                    <span className="font-medium text-ink tabular-nums">{String(val)}</span>
                  </div>
                ))}
              </div>
              <div className="rounded-xl border border-accent/25 bg-accent-soft/40 p-3.5 space-y-1.5">
                <div className="font-semibold text-accent">
                  AI Prediction ({activeVideo.ai_prediction_component}/30)
                </div>
                {Object.entries(activeVideo.score_breakdown?.ai_prediction || {}).map(([k, val]) => (
                  <div key={k} className="flex justify-between text-muted">
                    <span className="capitalize">{k.replace(/_/g, " ")}</span>
                    <span className="font-medium text-ink tabular-nums">{String(val)}</span>
                  </div>
                ))}
              </div>
            </div>

            <p className="text-xs text-muted leading-relaxed">{activeVideo.score_explanation}</p>

            <div className="rounded-xl border border-hairline bg-elevated p-3 text-xs text-muted">
              <strong>Rights Notice:</strong> Only download and process videos you own or hold explicit permission to reuse. Upload your authorised source file in <em>Video Library</em> to generate Shorts.
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
