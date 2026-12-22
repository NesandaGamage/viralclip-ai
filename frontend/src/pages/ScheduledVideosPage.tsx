import React, { useCallback, useEffect, useState } from "react";
import { CalendarClock, RefreshCw, RotateCcw, XCircle } from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { NavPage, UploadJob } from "../types/api";
import { EmptyState, StatusPill } from "../components/ui";

export const ScheduledVideosPage: React.FC<{
  onNavigate: (page: NavPage) => void;
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onNavigate, onToast }) => {
  const [items, setItems] = useState<UploadJob[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const data = await api.get<UploadJob[]>("/api/youtube/uploads?status=scheduled,pending,failed,canceled");
      setItems(data);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load schedule queue.");
    } finally {
      setLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    load();
  }, [load]);

  const handleRetry = async (u: UploadJob) => {
    try {
      await api.post(`/api/youtube/uploads/${u.id}/retry`);
      onToast("success", `Re-queued upload for "${u.title}".`);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Retry failed.");
    }
  };

  const handleCancel = async (u: UploadJob) => {
    try {
      await api.post(`/api/youtube/uploads/${u.id}/cancel`);
      onToast("info", `Canceled "${u.title}".`);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Cancel failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Scheduled Videos
          </h1>
          <p className="mt-1 text-sm text-muted">
            Manage upcoming scheduled Shorts, pending uploads, and retries.
          </p>
        </div>
        <button onClick={load} className="btn-secondary !px-3.5" disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {items.length === 0 ? (
        <EmptyState
          icon={<CalendarClock className="h-5 w-5" />}
          title="No scheduled or pending Shorts"
          description="Schedule a rendered Short in Upload Manager and our background scheduler will automatically publish it at the configured time."
          action={
            <button onClick={() => onNavigate("uploads")} className="btn-primary">
              Go to Upload Manager
            </button>
          }
        />
      ) : (
        <div className="space-y-3">
          {items.map((u) => (
            <div key={u.id} className="card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <StatusPill status={u.status} />
                  <span className="text-xs text-muted capitalize">{u.privacy_status}</span>
                  <span className="text-xs text-faint tabular-nums">
                    {u.publish_at ? `Publish: ${formatDateTime(u.publish_at)}` : `Created: ${formatDateTime(u.created_at)}`}
                  </span>
                </div>
                <h3 className="text-sm font-semibold text-ink truncate">{u.title}</h3>
                {u.error_message && (
                  <p className="text-xs text-red-600 dark:text-red-400">{u.error_message}</p>
                )}
              </div>

              <div className="flex items-center gap-2 shrink-0">
                {(u.status === "failed" || u.status === "canceled") && (
                  <button onClick={() => handleRetry(u)} className="btn-primary !py-2 text-xs">
                    <RotateCcw className="h-3.5 w-3.5" /> Retry
                  </button>
                )}
                {(u.status === "scheduled" || u.status === "pending") && (
                  <button onClick={() => handleCancel(u)} className="btn-danger !py-2 text-xs">
                    <XCircle className="h-3.5 w-3.5" /> Cancel
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
