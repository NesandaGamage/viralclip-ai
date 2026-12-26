import React, { useCallback, useEffect, useState } from "react";
import {
  CalendarClock,
  ExternalLink,
  RefreshCw,
  Share2,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import { sendLocalNotification, shareContent } from "../lib/native";
import type {
  GeneratedClip,
  NavPage,
  PrivacyStatus,
  UploadJob,
  YouTubeConnection,
} from "../types/api";
import { EmptyState, ProgressBar, StatusPill } from "../components/ui";
import { VideoPreviewPlayer } from "../components/VideoPreviewPlayer";

export const UploadManagerPage: React.FC<{
  selectedClipId: string;
  onSelectClip: (id: string) => void;
  onNavigate: (page: NavPage) => void;
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ selectedClipId, onSelectClip, onNavigate, onToast }) => {
  const [clips, setClips] = useState<GeneratedClip[]>([]);
  const [uploads, setUploads] = useState<UploadJob[]>([]);
  const [ytConn, setYtConn] = useState<YouTubeConnection | null>(null);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [hashtagsText, setHashtagsText] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [pinnedComment, setPinnedComment] = useState("");
  const [privacy, setPrivacy] = useState<PrivacyStatus>("private");
  const [mode, setMode] = useState<"immediate" | "schedule">("immediate");
  const [publishAt, setPublishAt] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const load = useCallback(async () => {
    try {
      const [c, u, yt] = await Promise.all([
        api.get<GeneratedClip[]>("/api/clips"),
        api.get<UploadJob[]>("/api/youtube/uploads"),
        api.get<YouTubeConnection>("/api/youtube/status"),
      ]);
      setClips(c);
      setUploads(u);
      setYtConn(yt);
      if (!selectedClipId && c.length > 0) {
        const rendered = c.find((x) => x.is_rendered) || c[0];
        onSelectClip(rendered.id);
      }
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load upload manager.");
    }
  }, [selectedClipId, onSelectClip, onToast]);

  useEffect(() => {
    load();
    const id = setInterval(load, 8000);
    return () => clearInterval(id);
  }, [load]);

  const activeClip = clips.find((c) => c.id === selectedClipId) || clips[0] || null;

  useEffect(() => {
    if (activeClip) {
      setTitle(activeClip.youtube_title || activeClip.title.slice(0, 100));
      setDescription(activeClip.youtube_description || "");
      setHashtagsText((activeClip.hashtags || []).join(" "));
      setTagsText((activeClip.tags || []).join(", "));
      setPinnedComment(activeClip.pinned_comment || "");
    }
  }, [activeClip?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleRegenerateMeta = async () => {
    if (!activeClip) return;
    try {
      const updated = await api.post<GeneratedClip>(`/api/clips/${activeClip.id}/regenerate-metadata`);
      setTitle(updated.youtube_title);
      setDescription(updated.youtube_description);
      setHashtagsText((updated.hashtags || []).join(" "));
      setTagsText((updated.tags || []).join(", "));
      setPinnedComment(updated.pinned_comment);
      onToast("success", `Regenerated metadata (${updated.metadata_engine}).`);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Metadata regeneration failed.");
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeClip) return;
    setSubmitting(true);
    try {
      const hashtags = hashtagsText
        .split(/\s+/)
        .map((s) => s.trim())
        .filter(Boolean);
      const tags = tagsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      // Persist edited metadata on clip first
      await api.put(`/api/clips/${activeClip.id}/metadata`, {
        youtube_title: title,
        youtube_description: description,
        hashtags,
        tags,
        pinned_comment: pinnedComment,
      });

      await api.post("/api/youtube/uploads", {
        clip_id: activeClip.id,
        title,
        description,
        hashtags,
        tags,
        privacy_status: privacy,
        mode,
        publish_at: mode === "schedule" && publishAt ? new Date(publishAt).toISOString() : null,
      });

      if (mode === "schedule") {
        void sendLocalNotification("Short Scheduled", `"${title}" is scheduled for YouTube upload.`);
      }
      onToast(
        "success",
        mode === "schedule"
          ? "Short scheduled for publishing to YouTube."
          : "Queued direct upload via official YouTube Data API v3."
      );
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Upload Manager
          </h1>
          <p className="mt-1 text-sm text-muted">
            Preview your final vertical Short, refine SEO metadata, and upload directly via official YouTube Data API v3.
          </p>
        </div>
        {clips.length > 0 && (
          <select
            value={activeClip?.id || ""}
            onChange={(e) => onSelectClip(e.target.value)}
            className="input sm:max-w-xs"
            aria-label="Choose clip to publish"
          >
            {clips.map((c) => (
              <option key={c.id} value={c.id}>
                {c.is_rendered ? "[Rendered] " : "[Candidate] "}
                {c.title}
              </option>
            ))}
          </select>
        )}
      </div>

      {!ytConn?.connected && (
        <div className="card p-5 border-amber-500/30 bg-amber-500/5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="text-xs leading-relaxed">
            <div className="font-semibold text-ink">No YouTube Channel Connected</div>
            <p className="text-muted mt-0.5">
              {ytConn?.oauth_configured
                ? "Connect your YouTube account with Google OAuth 2.0 to enable direct uploads."
                : "Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your backend environment, then connect your channel. Uploads are never simulated."}
            </p>
          </div>
          <button onClick={() => onNavigate("settings")} className="btn-primary text-xs shrink-0">
            Connect YouTube
          </button>
        </div>
      )}

      {!activeClip ? (
        <EmptyState
          icon={<UploadCloud className="h-5 w-5" />}
          title="No clips ready to publish"
          description="Render a 1080×1920 vertical Short in AI Clip Generator first, then preview and upload it here."
          action={
            <button onClick={() => onNavigate("generator")} className="btn-primary">
              Go to AI Clip Generator
            </button>
          }
        />
      ) : (
        <form onSubmit={handleUpload} className="grid xl:grid-cols-12 gap-6 items-start">
          <div className="xl:col-span-4 card p-6 flex flex-col items-center gap-3">
            <VideoPreviewPlayer clip={activeClip} showOverlayCaptions={!activeClip.is_rendered} />
            <div className="text-center text-xs text-muted">
              {activeClip.is_rendered ? (
                <span className="text-emerald-600 dark:text-emerald-400 font-medium">
                  Final 1080×1920 MP4 ready
                </span>
              ) : (
                <span className="text-amber-600 dark:text-amber-400 font-medium">
                  Render clip in AI Clip Generator before uploading
                </span>
              )}
            </div>
          </div>

          <div className="xl:col-span-8 card p-6 space-y-4">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-ink">Metadata & Publishing Options</h2>
              <button
                type="button"
                onClick={handleRegenerateMeta}
                className="btn-secondary !py-1.5 text-xs"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Regenerate AI Copy
              </button>
            </div>

            <div>
              <div className="flex justify-between">
                <label className="label">YouTube Shorts Title</label>
                <span className="text-[11px] text-faint tabular-nums">{title.length}/100</span>
              </div>
              <input
                type="text"
                required
                maxLength={100}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="input"
              />
            </div>

            <div>
              <label className="label">SEO Description</label>
              <textarea
                rows={4}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="input resize-y"
              />
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label className="label">Hashtags (space-separated)</label>
                <input
                  type="text"
                  value={hashtagsText}
                  onChange={(e) => setHashtagsText(e.target.value)}
                  placeholder="#Shorts #Science #Tech"
                  className="input"
                />
              </div>
              <div>
                <label className="label">Tags (comma-separated)</label>
                <input
                  type="text"
                  value={tagsText}
                  onChange={(e) => setTagsText(e.target.value)}
                  placeholder="technology, innovation, shorts"
                  className="input"
                />
              </div>
            </div>

            <div>
              <label className="label">Optional Pinned Comment</label>
              <input
                type="text"
                value={pinnedComment}
                onChange={(e) => setPinnedComment(e.target.value)}
                className="input"
              />
            </div>

            <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-hairline">
              <div>
                <label className="label">Visibility</label>
                <select
                  value={privacy}
                  onChange={(e) => setPrivacy(e.target.value as PrivacyStatus)}
                  className="input"
                >
                  <option value="private">Private (Review first)</option>
                  <option value="unlisted">Unlisted</option>
                  <option value="public">Public</option>
                </select>
              </div>
              <div>
                <label className="label">Publish Timing</label>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as "immediate" | "schedule")}
                  className="input"
                >
                  <option value="immediate">Upload immediately</option>
                  <option value="schedule">Schedule upload</option>
                </select>
              </div>
            </div>

            {mode === "schedule" && (
              <div>
                <label className="label">Scheduled Date & Time (Local)</label>
                <input
                  type="datetime-local"
                  required
                  value={publishAt}
                  onChange={(e) => setPublishAt(e.target.value)}
                  className="input"
                />
                <p className="mt-1 text-[11px] text-faint">
                  Scheduled uploads are held privately until the selected publish time per YouTube Data API rules.
                </p>
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="submit"
                disabled={submitting || !ytConn?.connected || !activeClip.is_rendered}
                className="btn-primary"
              >
                {mode === "schedule" ? (
                  <CalendarClock className="h-4 w-4" />
                ) : (
                  <UploadCloud className="h-4 w-4" />
                )}
                <span>
                  {submitting
                    ? "Submitting..."
                    : mode === "schedule"
                    ? "Schedule Short"
                    : "Upload to YouTube"}
                </span>
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Upload History Table */}
      <section className="card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-ink">Recent Uploads ({uploads.length})</h2>
          <button onClick={load} className="btn-secondary !py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
        {uploads.length === 0 ? (
          <p className="text-xs text-muted py-4">No YouTube upload jobs submitted yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-hairline text-faint uppercase text-[10px]">
                  <th className="pb-2.5 pr-4">Title</th>
                  <th className="pb-2.5 pr-4">Visibility</th>
                  <th className="pb-2.5 pr-4">Status</th>
                  <th className="pb-2.5 pr-4">Progress</th>
                  <th className="pb-2.5 pr-4">When</th>
                  <th className="pb-2.5">Link</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {uploads.map((u) => (
                  <tr key={u.id}>
                    <td className="py-3 pr-4 font-medium text-ink max-w-[240px] truncate">{u.title}</td>
                    <td className="py-3 pr-4 capitalize text-muted">{u.privacy_status}</td>
                    <td className="py-3 pr-4">
                      <StatusPill status={u.status} />
                    </td>
                    <td className="py-3 pr-4 min-w-[110px]">
                      <ProgressBar value={u.progress_percent} />
                    </td>
                    <td className="py-3 pr-4 text-muted tabular-nums">
                      {u.publish_at ? formatDateTime(u.publish_at) : formatDateTime(u.uploaded_at || u.created_at)}
                    </td>
                    <td className="py-3">
                      {u.youtube_url ? (
                        <div className="flex items-center gap-2">
                          <a
                            href={u.youtube_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-accent hover:underline"
                          >
                            Shorts <ExternalLink className="h-3 w-3" />
                          </a>
                          <button
                            type="button"
                            onClick={() => void shareContent(u.title, `Check out my new Short: ${u.title}`, u.youtube_url)}
                            aria-label="Share Short link"
                            className="text-muted hover:text-ink p-1"
                          >
                            <Share2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : u.error_message ? (
                        <span className="text-red-500 truncate block max-w-[180px]" title={u.error_message}>
                          {u.error_message}
                        </span>
                      ) : (
                        <span className="text-faint">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
};
