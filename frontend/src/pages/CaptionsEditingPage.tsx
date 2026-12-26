import React, { useCallback, useEffect, useState } from "react";
import { Captions, Download, Film, Save } from "lucide-react";
import { api, buildApiUrl, getAuthToken } from "../lib/api";
import { isNativePlatform, saveTextFileToDevice } from "../lib/native";
import { useAuth } from "../context/AuthContext";
import type {
  CaptionPresetId,
  CaptionSegment,
  CaptionStyle,
  GeneratedClip,
  NavPage,
} from "../types/api";
import { EmptyState } from "../components/ui";
import { VideoPreviewPlayer } from "../components/VideoPreviewPlayer";

export const CaptionsEditingPage: React.FC<{
  selectedClipId: string;
  onSelectClip: (id: string) => void;
  onNavigate: (page: NavPage) => void;
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ selectedClipId, onSelectClip, onNavigate, onToast }) => {
  const { config } = useAuth();
  const [clips, setClips] = useState<GeneratedClip[]>([]);
  const [preset, setPreset] = useState<CaptionPresetId>("modern");
  const [style, setStyle] = useState<CaptionStyle | null>(null);
  const [captions, setCaptions] = useState<CaptionSegment[]>([]);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await api.get<GeneratedClip[]>("/api/clips");
      setClips(data);
      if (!selectedClipId && data.length > 0) onSelectClip(data[0].id);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to load clips.");
    }
  }, [selectedClipId, onSelectClip, onToast]);

  useEffect(() => {
    load();
  }, [load]);

  const activeClip = clips.find((c) => c.id === selectedClipId) || clips[0] || null;

  useEffect(() => {
    if (activeClip) {
      setPreset(activeClip.caption_preset);
      setStyle(activeClip.caption_style);
      setCaptions(activeClip.captions || []);
    }
  }, [activeClip?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const presets = config?.caption_presets || [];

  const applyPreset = (id: CaptionPresetId) => {
    setPreset(id);
    const found = presets.find((p) => p.id === id);
    if (found) setStyle({ ...found.style });
  };

  const handleSave = async (reRender = false) => {
    if (!activeClip || !style) return;
    setSaving(true);
    try {
      const updated = await api.put<GeneratedClip>(`/api/clips/${activeClip.id}/captions`, {
        caption_preset: preset,
        caption_style: style,
        captions,
      });
      setClips((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      if (reRender) {
        await api.post(`/api/clips/${activeClip.id}/render`, {
          crop_mode: activeClip.crop_mode,
          burn_captions: true,
          caption_preset: preset,
        });
        onToast("success", "Captions saved and vertical FFmpeg re-render queued.");
      } else {
        onToast("success", "Caption style and edited text saved.");
      }
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save captions.");
    } finally {
      setSaving(false);
    }
  };

  const downloadSubtitle = async (fmt: "srt" | "vtt" | "ass") => {
    if (!activeClip) return;
    try {
      const token = getAuthToken();
      const resp = await fetch(buildApiUrl(`/api/clips/${activeClip.id}/export-subtitles?fmt=${fmt}`), {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!resp.ok) throw new Error("Export failed.");
      const text = await resp.text();
      const filename = `clip-${activeClip.id.slice(0, 8)}.${fmt}`;

      if (isNativePlatform()) {
        const uri = await saveTextFileToDevice(filename, text);
        if (uri) {
          onToast("success", `Saved ${filename} to Documents/ViralClipAI.`);
          return;
        }
      }

      const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Subtitle download failed.");
    }
  };

  const updateSegmentText = (idx: number, text: string) => {
    setCaptions((prev) =>
      prev.map((seg, i) => {
        if (i !== idx) return seg;
        const rawTokens = text.split(/\s+/).filter(Boolean);
        const span = Math.max(0.2, seg.end - seg.start);
        const step = span / Math.max(1, rawTokens.length);
        return {
          ...seg,
          text,
          words: rawTokens.map((w, wi) => ({
            word: w,
            start: Number((seg.start + wi * step).toFixed(3)),
            end: Number((seg.start + (wi + 1) * step).toFixed(3)),
            highlight: seg.words?.[wi]?.highlight ?? /\d/.test(w),
          })),
        };
      })
    );
  };

  const toggleWordHighlight = (segIdx: number, wordIdx: number) => {
    setCaptions((prev) =>
      prev.map((seg, i) =>
        i !== segIdx
          ? seg
          : {
              ...seg,
              words: seg.words.map((w, wi) => (wi === wordIdx ? { ...w, highlight: !w.highlight } : w)),
            }
      )
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
            Captions & Editing
          </h1>
          <p className="mt-1 text-sm text-muted">
            Customize animated subtitle presets, keyword highlights, safe-zone placement, and edit words before exporting.
          </p>
        </div>
        {clips.length > 0 && (
          <select
            value={activeClip?.id || ""}
            onChange={(e) => onSelectClip(e.target.value)}
            className="input sm:max-w-xs"
            aria-label="Choose clip to caption"
          >
            {clips.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>
        )}
      </div>

      {!activeClip || !style ? (
        <EmptyState
          icon={<Captions className="h-5 w-5" />}
          title="No clip selected"
          description="Generate candidate clips from an analysed video first, then return here to style and edit captions."
          action={
            <button onClick={() => onNavigate("library")} className="btn-primary">
              Go to Video Library
            </button>
          }
        />
      ) : (
        <div className="grid xl:grid-cols-12 gap-6 items-start">
          {/* Live 9:16 Preview */}
          <div className="xl:col-span-4 card p-6 flex flex-col items-center gap-4">
            <VideoPreviewPlayer
              clip={activeClip}
              liveStyle={style}
              liveCaptions={captions}
              showOverlayCaptions
            />
            <div className="w-full grid grid-cols-3 gap-2">
              <button onClick={() => downloadSubtitle("srt")} className="btn-secondary !py-2 text-xs">
                <Download className="h-3.5 w-3.5" /> SRT
              </button>
              <button onClick={() => downloadSubtitle("vtt")} className="btn-secondary !py-2 text-xs">
                <Download className="h-3.5 w-3.5" /> VTT
              </button>
              <button onClick={() => downloadSubtitle("ass")} className="btn-secondary !py-2 text-xs">
                <Download className="h-3.5 w-3.5" /> ASS
              </button>
            </div>
          </div>

          {/* Style & Text Controls */}
          <div className="xl:col-span-8 space-y-5">
            <div className="card p-5 space-y-4">
              <h2 className="text-sm font-semibold text-ink">Caption Presets</h2>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                {presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyPreset(p.id)}
                    className={`rounded-xl border p-3 text-left transition-all ${
                      preset === p.id
                        ? "border-accent bg-accent-soft text-accent"
                        : "border-hairline bg-elevated text-ink hover:bg-subtle"
                    }`}
                  >
                    <div className="text-xs font-semibold">{p.label}</div>
                    <div className="mt-1 text-[10px] text-faint line-clamp-2">{p.description}</div>
                  </button>
                ))}
              </div>

              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2">
                <div>
                  <label className="label">Font Family</label>
                  <select
                    value={style.font_family}
                    onChange={(e) => setStyle({ ...style, font_family: e.target.value })}
                    className="input"
                  >
                    <option value="DejaVu Sans">DejaVu Sans</option>
                    <option value="Liberation Sans">Liberation Sans</option>
                    <option value="DejaVu Serif">DejaVu Serif</option>
                  </select>
                </div>
                <div>
                  <label className="label">Size ({style.font_size}px)</label>
                  <input
                    type="range"
                    min={36}
                    max={96}
                    value={style.font_size}
                    onChange={(e) => setStyle({ ...style, font_size: Number(e.target.value) })}
                    className="w-full accent-accent mt-2"
                  />
                </div>
                <div>
                  <label className="label">Position (Safe Zone)</label>
                  <select
                    value={style.position}
                    onChange={(e) =>
                      setStyle({ ...style, position: e.target.value as CaptionStyle["position"] })
                    }
                    className="input"
                  >
                    <option value="bottom_safe">Bottom Safe Zone</option>
                    <option value="center">Center</option>
                    <option value="top_safe">Top Safe Zone</option>
                  </select>
                </div>
                <div>
                  <label className="label">Animation</label>
                  <select
                    value={style.animation}
                    onChange={(e) =>
                      setStyle({ ...style, animation: e.target.value as CaptionStyle["animation"] })
                    }
                    className="input"
                  >
                    <option value="highlight">Highlight</option>
                    <option value="pop">Pop Bounce</option>
                    <option value="fade">Soft Fade</option>
                    <option value="none">None</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-5 pt-1 text-xs">
                <label className="flex items-center gap-2">
                  <span className="text-muted">Text</span>
                  <input
                    type="color"
                    value={style.primary_color}
                    onChange={(e) => setStyle({ ...style, primary_color: e.target.value })}
                    className="h-7 w-9 rounded border border-hairline cursor-pointer"
                  />
                </label>
                <label className="flex items-center gap-2">
                  <span className="text-muted">Keyword</span>
                  <input
                    type="color"
                    value={style.highlight_color}
                    onChange={(e) => setStyle({ ...style, highlight_color: e.target.value })}
                    className="h-7 w-9 rounded border border-hairline cursor-pointer"
                  />
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={style.uppercase}
                    onChange={(e) => setStyle({ ...style, uppercase: e.target.checked })}
                    className="accent-accent"
                  />
                  <span>Uppercase</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={style.bold}
                    onChange={(e) => setStyle({ ...style, bold: e.target.checked })}
                    className="accent-accent"
                  />
                  <span>Bold</span>
                </label>
              </div>
            </div>

            {/* Editable Phrase Segments & Keyword Toggles */}
            <div className="card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  Synchronized Captions ({captions.length} segments)
                </h2>
                <span className="text-[11px] text-faint">Click any word chip to toggle keyword highlight</span>
              </div>

              {captions.length === 0 ? (
                <p className="text-xs text-muted py-6 text-center">
                  No caption segments were extracted for this clip (source video may not contain speech).
                </p>
              ) : (
                <div className="space-y-3 max-h-[380px] overflow-y-auto pr-1">
                  {captions.map((seg, sIdx) => (
                    <div key={seg.id} className="rounded-xl border border-hairline bg-elevated p-3 space-y-2">
                      <div className="flex items-center justify-between text-[11px] text-faint tabular-nums">
                        <span>Segment {sIdx + 1}</span>
                        <span>
                          {seg.start.toFixed(2)}s – {seg.end.toFixed(2)}s
                        </span>
                      </div>
                      <input
                        type="text"
                        value={seg.text}
                        onChange={(e) => updateSegmentText(sIdx, e.target.value)}
                        className="input !py-2 text-xs"
                      />
                      <div className="flex flex-wrap gap-1.5">
                        {seg.words.map((w, wIdx) => (
                          <button
                            key={`${seg.id}-w-${wIdx}`}
                            type="button"
                            onClick={() => toggleWordHighlight(sIdx, wIdx)}
                            className={`rounded-md px-2 py-0.5 text-[11px] font-medium border transition-colors ${
                              w.highlight
                                ? "bg-amber-500/20 border-amber-500/40 text-ink"
                                : "bg-surface border-hairline text-muted hover:text-ink"
                            }`}
                          >
                            {w.word}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap justify-end gap-2 pt-3 border-t border-hairline">
                <button disabled={saving} onClick={() => handleSave(false)} className="btn-secondary text-xs">
                  <Save className="h-3.5 w-3.5" />
                  Save Changes
                </button>
                <button disabled={saving} onClick={() => handleSave(true)} className="btn-primary text-xs">
                  <Film className="h-3.5 w-3.5" />
                  Save & Re-Render Short
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
