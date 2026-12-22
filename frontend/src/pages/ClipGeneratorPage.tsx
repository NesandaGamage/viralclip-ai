import React, { useCallback, useEffect, useState } from "react";
import {
  Captions,
  Check,
  Film,
  RefreshCw,
  Scissors,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { api } from "../lib/api";
import { formatDuration } from "../lib/format";
import type { GeneratedClip, NavPage } from "../types/api";
import { EmptyState, StatusPill, ViralScoreBadge } from "../components/ui";
import { VideoPreviewPlayer } from "../components/VideoPreviewPlayer";

export const ClipGeneratorPage: React.FC<{
  onNavigate: (page: NavPage) => void;
  onSelectClip: (clipId: string) => void;
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onNavigate, onSelectClip, onToast }) => {
  const [clips, setClips] = useState<GeneratedClip[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string>("");
  const [cropMode, setCropMode] = useState<"auto_track" | "center" | "face_focus">("auto_track");
  const [burnCaptions, setBurnCaptions] = useState(true);
  const [startTrim, setStartTrim] = useState(0);
  const [endTrim, setEndTrim] = useState(30);

  const load = useCallback(async () => {
    try {
      const data = await api.get<GeneratedClip[]>("/api/clips");
      setClips(data);
      if (!selectedId && data.length > 0) {
        setSelectedId(data[0].id);
      }
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load clips.");
    } finally {
      setLoading(false);
    }
  }, [selectedId, onToast]);

  useEffect(() => {
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [load]);

  const activeClip = clips.find((c) => c.id === selectedId) || clips[0] || null;

  useEffect(() => {
    if (activeClip) {
      setCropMode(activeClip.crop_mode);
      setStartTrim(activeClip.start_seconds);
      setEndTrim(activeClip.end_seconds);
    }
  }, [activeClip?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleRender = async (clip: GeneratedClip) => {
    try {
      await api.post(`/api/clips/${clip.id}/render`, {
        crop_mode: cropMode,
        burn_captions: burnCaptions,
        start_seconds: startTrim,
        end_seconds: endTrim,
      });
      onToast("success", `Queued FFmpeg 1080×1920 vertical render for "${clip.title}".`);
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Render request failed.");
    }
  };

  const handleApprove = async (clip: GeneratedClip) => {
    try {
      const updated = await api.post<GeneratedClip>(`/api/clips/${clip.id}/approve`);
      setClips((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      onToast("info", updated.is_approved ? "Clip approved for publishing." : "Approval removed.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to update approval.");
    }
  };

  const handleDelete = async (clip: GeneratedClip) => {
    if (!window.confirm(`Delete clip "${clip.title}"?`)) return;
    try {
      await api.delete(`/api/clips/${clip.id}`);
      onToast("info", "Clip deleted.");
      if (selectedId === clip.id) setSelectedId("");
      await load();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            AI Clip Generator
          </h1>
          <p className="mt-1 text-sm text-muted">
            Inspect extracted high-retention moments, trim timestamps, choose OpenCV subject tracking, and render 9:16 1080×1920 Shorts.
          </p>
        </div>
        <button onClick={load} className="btn-secondary !px-3.5" disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {clips.length === 0 ? (
        <EmptyState
          icon={<Scissors className="h-5 w-5" />}
          title="No candidate clips yet"
          description="Analyse an authorised source video in Video Library to automatically extract 3–10 complete, sentence-bounded clips."
          action={
            <button onClick={() => onNavigate("library")} className="btn-primary">
              Go to Video Library
            </button>
          }
        />
      ) : (
        <div className="grid xl:grid-cols-12 gap-6 items-start">
          {/* Candidate Clips List */}
          <div className="xl:col-span-5 space-y-3">
            {clips.map((c) => {
              const selected = activeClip?.id === c.id;
              return (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full text-left card p-4 transition-all ${
                    selected ? "border-accent ring-1 ring-accent/30 bg-accent-soft/20" : "hover:bg-elevated"
                  }`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-ink line-clamp-1">{c.title}</div>
                      <div className="mt-0.5 text-[11px] text-faint truncate">
                        {c.source_video_title} • {formatDuration(c.start_seconds)} – {formatDuration(c.end_seconds)} ({c.duration_seconds.toFixed(0)}s)
                      </div>
                    </div>
                    <ViralScoreBadge score={c.viral_score} />
                  </div>

                  <p className="mt-2 text-xs text-muted line-clamp-2 italic">"{c.hook_text || c.rationale}"</p>

                  <div className="mt-3 flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-1.5">
                      <StatusPill status={c.render_status} />
                      {c.is_approved && <StatusPill status="approved" />}
                    </div>
                    <span className="text-[10px] font-mono text-faint">{c.score_engine}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Active Clip Inspector & 9:16 Renderer */}
          {activeClip && (
            <div className="xl:col-span-7 card p-6 space-y-6">
              <div className="flex flex-col sm:flex-row gap-6">
                <div className="shrink-0 flex justify-center">
                  <VideoPreviewPlayer clip={activeClip} showOverlayCaptions={!activeClip.is_rendered} compact />
                </div>

                <div className="flex-1 space-y-4 min-w-0">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap mb-1.5">
                      <StatusPill status={activeClip.render_status} />
                      <span className="text-[11px] text-faint">1080 × 1920 (9:16)</span>
                      <span className="text-[11px] text-faint">Engine: {activeClip.score_engine}</span>
                    </div>
                    <h2 className="text-lg font-semibold text-ink leading-snug">{activeClip.title}</h2>
                    <p className="mt-1.5 text-xs text-muted leading-relaxed">{activeClip.rationale}</p>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-xl bg-elevated border border-hairline p-2.5">
                      <div className="text-[10px] text-faint uppercase">Hook</div>
                      <div className="text-sm font-semibold text-ink tabular-nums">{activeClip.hook_score}</div>
                    </div>
                    <div className="rounded-xl bg-elevated border border-hairline p-2.5">
                      <div className="text-[10px] text-faint uppercase">Retention</div>
                      <div className="text-sm font-semibold text-ink tabular-nums">{activeClip.retention_score}</div>
                    </div>
                    <div className="rounded-xl bg-elevated border border-hairline p-2.5">
                      <div className="text-[10px] text-faint uppercase">Viral</div>
                      <div className="text-sm font-semibold text-ink tabular-nums">{activeClip.viral_score}</div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="label">Start (sec)</label>
                      <input
                        type="number"
                        step="0.5"
                        min={0}
                        value={startTrim}
                        onChange={(e) => setStartTrim(Number(e.target.value))}
                        className="input tabular-nums"
                      />
                    </div>
                    <div>
                      <label className="label">End (sec)</label>
                      <input
                        type="number"
                        step="0.5"
                        min={startTrim + 5}
                        value={endTrim}
                        onChange={(e) => setEndTrim(Number(e.target.value))}
                        className="input tabular-nums"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="label">Intelligent Reframing Mode</label>
                    <select
                      value={cropMode}
                      onChange={(e) => setCropMode(e.target.value as "auto_track" | "center" | "face_focus")}
                      className="input"
                    >
                      <option value="auto_track">Auto Track (Face + Motion Saliency)</option>
                      <option value="face_focus">Speaker Face Focus</option>
                      <option value="center">Center Crop (No Black Bars)</option>
                    </select>
                  </div>

                  <label className="flex items-center gap-2 text-xs text-ink cursor-pointer">
                    <input
                      type="checkbox"
                      checked={burnCaptions}
                      onChange={(e) => setBurnCaptions(e.target.checked)}
                      className="h-4 w-4 rounded accent-accent"
                    />
                    <span>Burn animated "{activeClip.caption_preset}" captions into MP4</span>
                  </label>

                  {activeClip.render_error && (
                    <div className="rounded-xl border border-red-500/25 bg-red-500/10 p-2.5 text-xs text-red-600 dark:text-red-400">
                      {activeClip.render_error}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2 pt-1">
                    <button onClick={() => handleRender(activeClip)} className="btn-primary !py-2 text-xs flex-1">
                      <Film className="h-3.5 w-3.5" />
                      <span>{activeClip.is_rendered ? "Re-Render 9:16" : "Render 1080×1920"}</span>
                    </button>
                    <button onClick={() => handleApprove(activeClip)} className="btn-secondary !py-2 text-xs">
                      <Check className="h-3.5 w-3.5" />
                      <span>{activeClip.is_approved ? "Approved" : "Approve"}</span>
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      onClick={() => {
                        onSelectClip(activeClip.id);
                        onNavigate("captions");
                      }}
                      className="btn-secondary !py-2 text-xs flex-1"
                    >
                      <Captions className="h-3.5 w-3.5" />
                      Edit Captions
                    </button>
                    <button
                      onClick={() => {
                        onSelectClip(activeClip.id);
                        onNavigate("uploads");
                      }}
                      className="btn-secondary !py-2 text-xs flex-1"
                    >
                      <UploadCloud className="h-3.5 w-3.5" />
                      Publish Short
                    </button>
                    <button
                      onClick={() => handleDelete(activeClip)}
                      className="btn-secondary !p-2 text-red-500 hover:bg-red-500/10"
                      aria-label="Delete clip"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
