import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  FileVideo,
  Play,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api, mediaUrl, uploadVideoResumable } from "../lib/api";
import { formatBytes, formatDuration } from "../lib/format";
import { pickVideoViaGalleryPermissionCheck } from "../lib/native";
import type { BackgroundJob, CaptionPresetId, NavPage, SourceVideo } from "../types/api";
import { EmptyState, Modal, ProgressBar, StatusPill } from "../components/ui";
import { RightsModal } from "../components/RightsModal";

export const VideoLibraryPage: React.FC<{
  onNavigate: (page: NavPage) => void;
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onNavigate, onToast }) => {
  const [videos, setVideos] = useState<SourceVideo[]>([]);
  const [jobs, setJobs] = useState<BackgroundJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadPct, setUploadPct] = useState(0);
  const [uploadBytesLabel, setUploadBytesLabel] = useState("");
  const uploadAbortRef = useRef<AbortController | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [rightsTarget, setRightsTarget] = useState<SourceVideo | null>(null);
  const [analyzeTarget, setAnalyzeTarget] = useState<SourceVideo | null>(null);
  const [maxClips, setMaxClips] = useState(6);
  const [minClipSec, setMinClipSec] = useState(15);
  const [maxClipSec, setMaxClipSec] = useState(60);
  const [preset, setPreset] = useState<CaptionPresetId>("modern");
  const [autoRender, setAutoRender] = useState(true);

  const load = useCallback(async () => {
    try {
      const [v, j] = await Promise.all([
        api.get<SourceVideo[]>("/api/videos"),
        api.get<BackgroundJob[]>("/api/jobs?limit=25"),
      ]);
      setVideos(v);
      setJobs(j);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load video library.");
    } finally {
      setLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [load]);

  const handleUploadFile = async (file: File) => {
    setUploading(true);
    setUploadPct(0);
    setUploadBytesLabel(`0 / ${formatBytes(file.size)}`);
    const controller = new AbortController();
    uploadAbortRef.current = controller;
    try {
      const created = await uploadVideoResumable(file, {
        title: file.name.replace(/\.[^.]+$/, ""),
        signal: controller.signal,
        onProgress: (pct, sent, total) => {
          setUploadPct(pct);
          setUploadBytesLabel(`${formatBytes(sent)} / ${formatBytes(total)}`);
        },
      });
      onToast("success", `Uploaded "${created.title}". Confirm copyright rights to begin AI analysis.`);
      setRightsTarget(created);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Upload failed.");
    } finally {
      uploadAbortRef.current = null;
      setUploading(false);
      setUploadPct(0);
      setUploadBytesLabel("");
    }
  };

  const handleConfirmRights = async (basis: string, notes: string) => {
    if (!rightsTarget) return;
    await api.post(`/api/videos/${rightsTarget.id}/confirm-rights`, {
      confirmed: true,
      rights_basis: basis,
      rights_notes: notes,
    });
    onToast("success", "Copyright and reuse permissions recorded.");
    await load();
  };

  const handleStartAnalysis = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!analyzeTarget) return;
    try {
      await api.post(`/api/videos/${analyzeTarget.id}/analyze`, {
        max_clips: maxClips,
        min_clip_seconds: minClipSec,
        max_clip_seconds: maxClipSec,
        caption_preset: preset,
        auto_render: autoRender,
      });
      onToast("success", `Queued Whisper transcription & AI analysis for "${analyzeTarget.title}".`);
      setAnalyzeTarget(null);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to queue analysis.");
    }
  };

  const handleDelete = async (video: SourceVideo) => {
    if (!window.confirm(`Delete "${video.title}" and all generated clips?`)) return;
    try {
      await api.delete(`/api/videos/${video.id}`);
      onToast("info", `Deleted "${video.title}".`);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed.");
    }
  };

  const latestJobFor = (videoId: string) =>
    jobs.find((j) => j.entity_id === videoId && (j.status === "queued" || j.status === "running" || j.status === "failed"));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Video Library
          </h1>
          <p className="mt-1 text-sm text-muted">
            Upload authorised long-form source files, confirm permissions, and run Whisper + AI clip extraction.
          </p>
        </div>
        <button onClick={load} className="btn-secondary !px-3.5" disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Resumable Upload Dropzone / Android Picker */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          const f = e.dataTransfer.files?.[0];
          if (f) void handleUploadFile(f);
        }}
        className={`card p-6 sm:p-8 border-2 border-dashed text-center transition-all ${
          dragActive ? "border-accent bg-accent-soft/40" : "border-hairline hover:border-accent/40"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".mp4,.mov,.mkv,.webm,.m4v,.avi,video/*"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) void handleUploadFile(f);
            e.target.value = "";
          }}
        />
        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-accent-soft text-accent">
          <Upload className="h-5 w-5" />
        </div>
        <h2 className="text-base font-semibold text-ink">
          {uploading ? `Uploading ${uploadPct.toFixed(0)}%...` : "Upload authorised source video"}
        </h2>
        <p className="mt-1 text-xs text-muted">
          MP4, MOV, MKV, WebM or AVI • Chunked resumable upload for reliable mobile transfers.
        </p>

        {uploading && (
          <div className="max-w-sm mx-auto mt-4 space-y-1.5">
            <ProgressBar value={uploadPct} />
            <div className="flex justify-between text-[11px] text-faint tabular-nums">
              <span>{uploadBytesLabel}</span>
              <button
                type="button"
                onClick={() => uploadAbortRef.current?.abort()}
                className="text-red-500 font-medium hover:underline"
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {!uploading && (
          <button
            type="button"
            onClick={() => {
              void (async () => {
                await pickVideoViaGalleryPermissionCheck();
                fileInputRef.current?.click();
              })();
            }}
            className="btn-primary mt-4"
          >
            Select Video File
          </button>
        )}
      </div>

      {videos.length === 0 ? (
        <EmptyState
          icon={<FileVideo className="h-5 w-5" />}
          title="Your library is empty"
          description="Upload a long-form video you own or have permission to edit. FFprobe extracts real specs, Whisper transcribes the audio, and OpenCV detects visual scene transitions."
        />
      ) : (
        <div className="grid md:grid-cols-2 gap-5">
          {videos.map((v) => {
            const activeJob = latestJobFor(v.id);
            return (
              <article key={v.id} className="card overflow-hidden flex flex-col">
                <div className="relative aspect-video bg-subtle">
                  {v.has_thumbnail ? (
                    <img
                      src={mediaUrl(`/api/videos/${v.id}/thumbnail`)}
                      alt={v.title}
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="h-full w-full flex items-center justify-center text-faint">
                      <FileVideo className="h-8 w-8" />
                    </div>
                  )}
                  <span className="absolute bottom-2 right-2 rounded-md bg-black/75 px-2 py-0.5 text-[11px] text-white tabular-nums">
                    {formatDuration(v.duration_seconds)}
                  </span>
                  <div className="absolute top-2.5 left-2.5 flex items-center gap-1.5">
                    <StatusPill status={v.status} />
                  </div>
                </div>

                <div className="p-4 flex-1 flex flex-col gap-3">
                  <div>
                    <h3 className="text-sm font-semibold text-ink line-clamp-1">{v.title}</h3>
                    <p className="mt-0.5 text-[11px] text-faint tabular-nums">
                      {v.width}×{v.height} • {v.fps.toFixed(0)} fps • {formatBytes(v.file_size_bytes)} • {v.codec || "video"}
                      {v.has_audio ? " • Audio" : " • No audio"}
                    </p>
                  </div>

                  {/* Rights Indicator */}
                  <div className="flex items-center justify-between rounded-xl border border-hairline bg-elevated px-3 py-2 text-xs">
                    <span className="flex items-center gap-1.5">
                      {v.rights_confirmed ? (
                        <>
                          <ShieldCheck className="h-4 w-4 text-emerald-500" />
                          <span className="text-ink font-medium capitalize">
                            Rights confirmed ({v.rights_basis.replace(/_/g, " ")})
                          </span>
                        </>
                      ) : (
                        <>
                          <ShieldAlert className="h-4 w-4 text-amber-500" />
                          <span className="text-amber-700 dark:text-amber-400 font-medium">
                            Confirmation required
                          </span>
                        </>
                      )}
                    </span>
                    {!v.rights_confirmed && (
                      <button
                        onClick={() => setRightsTarget(v)}
                        className="text-accent font-medium hover:underline"
                      >
                        Confirm
                      </button>
                    )}
                  </div>

                  {/* Live Job Progress */}
                  {activeJob && (
                    <div className="space-y-1.5 rounded-xl bg-accent-soft/40 border border-accent/20 p-3">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="font-medium text-accent truncate">{activeJob.step_message}</span>
                        <span className="text-ink tabular-nums font-semibold">{activeJob.progress_percent}%</span>
                      </div>
                      <ProgressBar value={activeJob.progress_percent} />
                      {activeJob.error_message && (
                        <p className="text-[11px] text-red-600 dark:text-red-400">{activeJob.error_message}</p>
                      )}
                    </div>
                  )}

                  {v.error_message && !activeJob && (
                    <div className="rounded-xl border border-red-500/20 bg-red-500/10 p-2.5 text-[11px] text-red-600 dark:text-red-400">
                      {v.error_message}
                    </div>
                  )}

                  {v.transcript_segment_count > 0 && (
                    <div className="text-[11px] text-muted space-y-1">
                      <div className="font-medium text-ink">
                        {v.transcript_segment_count} transcript segments • {v.scene_cut_count} scene cuts • {v.clip_count} clips
                      </div>
                      <p className="line-clamp-2 text-faint">"{v.transcript_preview}"</p>
                      <div className="text-[10px] text-faint">
                        Engines: {v.whisper_engine || "—"} / {v.analysis_engine || "—"}
                      </div>
                    </div>
                  )}

                  <div className="mt-auto pt-2 flex flex-wrap gap-2">
                    <button
                      onClick={() => (v.rights_confirmed ? setAnalyzeTarget(v) : setRightsTarget(v))}
                      className="btn-primary !py-2 text-xs flex-1"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      <span>{v.clip_count > 0 ? "Re-Analyse" : "Analyse & Clip"}</span>
                    </button>
                    {v.clip_count > 0 && (
                      <button
                        onClick={() => onNavigate("generator")}
                        className="btn-secondary !py-2 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" />
                        <span>View {v.clip_count}</span>
                      </button>
                    )}
                    <button
                      onClick={() => handleDelete(v)}
                      className="btn-secondary !p-2 text-red-500 hover:bg-red-500/10"
                      aria-label="Delete video"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Rights Confirmation Modal */}
      <RightsModal
        open={!!rightsTarget}
        videoTitle={rightsTarget?.title || ""}
        onClose={() => setRightsTarget(null)}
        onConfirm={handleConfirmRights}
      />

      {/* Analyze Options Modal */}
      <Modal
        open={!!analyzeTarget}
        onClose={() => setAnalyzeTarget(null)}
        title="Configure Whisper & AI Analysis"
        subtitle={analyzeTarget?.title}
      >
        <form onSubmit={handleStartAnalysis} className="space-y-4">
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="label">Max Clips</label>
              <input
                type="number"
                min={1}
                max={10}
                value={maxClips}
                onChange={(e) => setMaxClips(Number(e.target.value))}
                className="input tabular-nums"
              />
            </div>
            <div>
              <label className="label">Min Sec</label>
              <input
                type="number"
                min={15}
                max={45}
                value={minClipSec}
                onChange={(e) => setMinClipSec(Number(e.target.value))}
                className="input tabular-nums"
              />
            </div>
            <div>
              <label className="label">Max Sec</label>
              <input
                type="number"
                min={20}
                max={60}
                value={maxClipSec}
                onChange={(e) => setMaxClipSec(Number(e.target.value))}
                className="input tabular-nums"
              />
            </div>
          </div>

          <div>
            <label className="label">Default Caption Preset</label>
            <select
              value={preset}
              onChange={(e) => setPreset(e.target.value as CaptionPresetId)}
              className="input"
            >
              <option value="modern">Modern</option>
              <option value="minimal">Minimal</option>
              <option value="bold_viral">Bold Viral</option>
              <option value="podcast">Podcast</option>
              <option value="documentary">Documentary</option>
            </select>
          </div>

          <label className="flex items-center gap-2.5 text-xs text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={autoRender}
              onChange={(e) => setAutoRender(e.target.checked)}
              className="h-4 w-4 rounded accent-accent"
            />
            <span>Automatically render 1080×1920 vertical Shorts via FFmpeg after analysis</span>
          </label>

          <p className="text-[11px] text-faint">
            Quality over quantity: AI selects variable-duration segments (15–60s) on complete sentence boundaries and skips filler moments.
          </p>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setAnalyzeTarget(null)} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" className="btn-primary">
              <Sparkles className="h-4 w-4" />
              Start Analysis
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
