import React, { useMemo, useRef, useState } from "react";
import { Eye, EyeOff, Film, Maximize2, X } from "lucide-react";
import { mediaUrl } from "../lib/api";
import type { CaptionSegment, CaptionStyle, GeneratedClip } from "../types/api";

export const VideoPreviewPlayer: React.FC<{
  clip: GeneratedClip;
  liveStyle?: CaptionStyle;
  liveCaptions?: CaptionSegment[];
  showOverlayCaptions?: boolean;
  compact?: boolean;
}> = ({ clip, liveStyle, liveCaptions, showOverlayCaptions = false, compact = false }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [showSafeZones, setShowSafeZones] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);

  const isRendered = clip.is_rendered;
  const videoSrc = isRendered
    ? mediaUrl(`/api/clips/${clip.id}/stream`)
    : mediaUrl(`/api/videos/${clip.source_video_id}/stream`);

  const style = liveStyle || clip.caption_style;
  const captions = liveCaptions || clip.captions || [];

  const activeCaption = useMemo(() => {
    if (!showOverlayCaptions) return null;
    const relTime = isRendered ? currentTime : Math.max(0, currentTime - clip.start_seconds);
    return (
      captions.find((c) => relTime >= c.start && relTime <= c.end) ||
      captions[0] ||
      null
    );
  }, [captions, currentTime, isRendered, clip.start_seconds, showOverlayCaptions]);

  const positionClass =
    style.position === "top_safe"
      ? "top-[16%]"
      : style.position === "center"
      ? "top-1/2 -translate-y-1/2"
      : "bottom-[22%]";

  const fontSizePx = Math.max(12, Math.min(28, Math.round(style.font_size * 0.28)));

  const renderFrame = (isFull: boolean) => (
    <div
      className={`relative overflow-hidden ${
        isFull
          ? "w-full max-w-[420px] max-h-[85vh] rounded-2xl"
          : `rounded-[26px] ${compact ? "w-48 sm:w-56" : "w-64 sm:w-72"}`
      } border border-hairline bg-black shadow-elevated aspect-[9/16]`}
    >
      <video
        ref={isFull ? undefined : videoRef}
        src={videoSrc}
        controls
        playsInline
        preload="metadata"
        onLoadedMetadata={(e) => {
          const el = e.currentTarget;
          if (!isRendered && clip.start_seconds > 0) {
            el.currentTime = clip.start_seconds;
          }
        }}
        onTimeUpdate={(e) => {
          const t = e.currentTarget.currentTime;
          if (!isFull) setCurrentTime(t);
          if (!isRendered && t > clip.end_seconds) {
            e.currentTarget.pause();
          }
        }}
        className="h-full w-full object-cover"
      />

      {showSafeZones && (
        <div className="pointer-events-none absolute inset-0">
          <div className="absolute inset-x-0 top-0 h-[12%] bg-red-500/20 border-b border-red-400/60 flex items-end justify-center pb-1">
            <span className="text-[9px] font-medium text-white/90">Top UI Zone</span>
          </div>
          <div className="absolute inset-y-[12%] right-0 w-[14%] bg-amber-500/20 border-l border-amber-400/60" />
          <div className="absolute inset-x-0 bottom-0 h-[20%] bg-red-500/20 border-t border-red-400/60 flex items-start justify-center pt-1">
            <span className="text-[9px] font-medium text-white/90">Shorts Title & Controls</span>
          </div>
        </div>
      )}

      {showOverlayCaptions && activeCaption && (
        <div className={`pointer-events-none absolute inset-x-3 flex justify-center px-1 ${positionClass}`}>
          <div
            key={activeCaption.id}
            className={`max-w-[90%] text-center leading-tight rounded-lg px-2.5 py-1.5 ${
              style.animation === "pop" ? "animate-caption-pop" : ""
            }`}
            style={{
              fontFamily: `${style.font_family}, sans-serif`,
              fontSize: `${fontSizePx}px`,
              fontWeight: style.bold ? 700 : 500,
              textTransform: style.uppercase ? "uppercase" : "none",
              backgroundColor:
                style.background_opacity > 0.05
                  ? `rgba(0,0,0,${style.background_opacity})`
                  : "transparent",
              textShadow:
                style.outline_width > 0
                  ? `0 2px 6px rgba(0,0,0,0.85), 0 0 ${Math.round(style.outline_width)}px ${style.outline_color}`
                  : "none",
            }}
          >
            {activeCaption.words && activeCaption.words.length > 0 ? (
              activeCaption.words.map((w, idx) => (
                <span
                  key={`${w.word}-${idx}`}
                  style={{
                    color: w.highlight ? style.highlight_color : style.primary_color,
                  }}
                >
                  {w.word}{" "}
                </span>
              ))
            ) : (
              <span style={{ color: style.primary_color }}>{activeCaption.text}</span>
            )}
          </div>
        </div>
      )}

      {!isRendered && (
        <div className="pointer-events-none absolute top-2.5 left-2.5 inline-flex items-center gap-1 rounded-full bg-black/65 px-2.5 py-0.5 text-[10px] font-medium text-white backdrop-blur-sm">
          <Film className="h-3 w-3" />
          Source preview
        </div>
      )}

      {!isFull && (
        <button
          type="button"
          onClick={() => setFullscreen(true)}
          aria-label="Full-screen preview"
          className="absolute top-2.5 right-2.5 rounded-full bg-black/65 p-1.5 text-white hover:bg-black/85 transition-colors"
        >
          <Maximize2 className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );

  return (
    <div className="flex flex-col items-center gap-2.5">
      {renderFrame(false)}

      <button
        type="button"
        onClick={() => setShowSafeZones((v) => !v)}
        className="inline-flex items-center gap-1.5 text-[11px] font-medium text-muted hover:text-ink transition-colors"
      >
        {showSafeZones ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
        {showSafeZones ? "Hide Shorts safe zones" : "Show Shorts safe zones"}
      </button>

      {fullscreen && (
        <div className="fixed inset-0 z-50 bg-black/92 backdrop-blur-sm flex flex-col items-center justify-center p-4 safe-pt safe-pb">
          <button
            type="button"
            onClick={() => setFullscreen(false)}
            aria-label="Close full-screen preview"
            className="absolute top-4 right-4 rounded-full bg-white/15 p-2.5 text-white hover:bg-white/25 safe-pt"
          >
            <X className="h-5 w-5" />
          </button>
          {renderFrame(true)}
        </div>
      )}
    </div>
  );
};
