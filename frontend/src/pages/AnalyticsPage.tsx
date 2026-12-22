import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, ExternalLink, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import { formatDateTime, formatNumber } from "../lib/format";
import type { AnalyticsOverview } from "../types/api";
import { EmptyState, StatCard } from "../components/ui";

export const AnalyticsPage: React.FC<{
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onToast }) => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [syncing, setSyncing] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.get<AnalyticsOverview>("/api/analytics/overview");
      setData(res);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load analytics.");
    }
  }, [onToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleSync = async () => {
    setSyncing(true);
    try {
      const res = await api.post<{ synced_count: number }>("/api/analytics/sync");
      onToast("success", `Synced live YouTube metrics for ${res.synced_count} Short(s).`);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Analytics sync failed.");
    } finally {
      setSyncing(false);
    }
  };

  const weightChartData = Object.entries(data?.score_weights || {}).map(([key, val]) => ({
    metric: key.replace(/_/g, " "),
    weight: Math.round(val * 100),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Analytics
          </h1>
          <p className="mt-1 text-sm text-muted">
            Real performance synced from YouTube Data API v3, feeding back into future clip selection weights.
          </p>
        </div>
        <button onClick={handleSync} disabled={syncing} className="btn-primary">
          <RefreshCw className={`h-4 w-4 ${syncing ? "animate-spin" : ""}`} />
          <span>{syncing ? "Syncing..." : "Sync from YouTube"}</span>
        </button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Uploaded Shorts" value={data ? formatNumber(data.total_uploaded) : "—"} />
        <StatCard label="Total Views" value={data ? formatNumber(data.total_views) : "—"} />
        <StatCard label="Avg Engagement" value={data ? `${data.avg_engagement_rate.toFixed(2)}%` : "—"} />
        <StatCard label="Success Rate" value={data ? `${data.upload_success_rate.toFixed(1)}%` : "—"} />
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        <section className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">Views by Caption Preset</h2>
          {!data || data.views_by_preset.length === 0 ? (
            <p className="text-xs text-muted py-12 text-center">
              Publish Shorts and sync metrics to compare real views across caption styles.
            </p>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.views_by_preset}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(140,140,150,0.2)" />
                  <XAxis dataKey="preset" tick={{ fontSize: 11, fill: "#86868b" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#86868b" }} />
                  <Tooltip />
                  <Bar dataKey="views" fill="#0071e3" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-ink">AI Scoring Feedback Weights (%)</h2>
          <p className="text-[11px] text-muted">{data?.feedback_note}</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={weightChartData} layout="vertical" margin={{ left: 28 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(140,140,150,0.2)" />
                <XAxis type="number" unit="%" tick={{ fontSize: 11, fill: "#86868b" }} />
                <YAxis type="category" dataKey="metric" width={115} tick={{ fontSize: 11, fill: "#86868b" }} />
                <Tooltip />
                <Bar dataKey="weight" fill="#10b981" radius={[0, 8, 8, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {!data || data.shorts.length === 0 ? (
        <EmptyState
          icon={<BarChart3 className="h-5 w-5" />}
          title="No published Shorts tracked yet"
          description="Once you upload rendered Shorts via your connected YouTube channel, live view, like, and comment snapshots will appear here."
        />
      ) : (
        <section className="card p-5 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-hairline text-faint uppercase text-[10px]">
                <th className="pb-2.5 pr-4">Short</th>
                <th className="pb-2.5 pr-4">Preset</th>
                <th className="pb-2.5 pr-4">Predicted Score</th>
                <th className="pb-2.5 pr-4">Views</th>
                <th className="pb-2.5 pr-4">Likes</th>
                <th className="pb-2.5 pr-4">Engagement</th>
                <th className="pb-2.5">Synced</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {data.shorts.map((s) => (
                <tr key={s.upload_job_id}>
                  <td className="py-3 pr-4">
                    <a
                      href={s.youtube_url}
                      target="_blank"
                      rel="noreferrer"
                      className="font-medium text-ink hover:text-accent inline-flex items-center gap-1"
                    >
                      {s.title} <ExternalLink className="h-3 w-3 shrink-0" />
                    </a>
                  </td>
                  <td className="py-3 pr-4 capitalize text-muted">{s.caption_preset.replace(/_/g, " ")}</td>
                  <td className="py-3 pr-4 tabular-nums">{s.viral_score_predicted.toFixed(1)}</td>
                  <td className="py-3 pr-4 font-semibold tabular-nums">{formatNumber(s.views)}</td>
                  <td className="py-3 pr-4 tabular-nums">{formatNumber(s.likes)}</td>
                  <td className="py-3 pr-4 tabular-nums">{s.engagement_rate.toFixed(2)}%</td>
                  <td className="py-3 text-faint">{formatDateTime(s.last_captured_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
};
