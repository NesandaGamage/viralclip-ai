import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Link2, Save, ShieldCheck, Unlink, AlertCircle } from "lucide-react";
import { api } from "../lib/api";
import { formatNumber } from "../lib/format";
import { useAuth } from "../context/AuthContext";
import type { CaptionPresetId, PrivacyStatus, YouTubeConnection } from "../types/api";
import { StatusPill } from "../components/ui";

export const SettingsPage: React.FC<{
  onToast: (type: "success" | "error" | "info" | "warning", message: string) => void;
}> = ({ onToast }) => {
  const { user, config, refreshUser, refreshConfig } = useAuth();
  const [yt, setYt] = useState<YouTubeConnection | null>(null);
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [defaultPreset, setDefaultPreset] = useState<CaptionPresetId>(user?.default_caption_preset || "modern");
  const [defaultPrivacy, setDefaultPrivacy] = useState<PrivacyStatus>(user?.default_privacy_status || "private");
  const [autoPublish, setAutoPublish] = useState(!!user?.auto_publish_enabled);
  const [saving, setSaving] = useState(false);

  const loadYt = useCallback(async () => {
    try {
      const status = await api.get<YouTubeConnection>("/api/youtube/status");
      setYt(status);
    } catch {
      // Ignore
    }
  }, []);

  useEffect(() => {
    loadYt();
    refreshConfig();
    const params = new URLSearchParams(window.location.search);
    if (params.get("youtube_connected") === "1") {
      onToast("success", "YouTube channel connected securely via OAuth 2.0.");
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("youtube_error")) {
      onToast("error", `YouTube OAuth error: ${params.get("youtube_error")}`);
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [loadYt, refreshConfig, onToast]);

  const handleSavePrefs = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await api.patch("/api/auth/settings", {
        full_name: fullName,
        default_caption_preset: defaultPreset,
        default_privacy_status: defaultPrivacy,
        auto_publish_enabled: autoPublish,
      });
      await refreshUser();
      onToast("success", "Preferences saved.");
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleConnectYouTube = async () => {
    try {
      const res = await api.post<{ authorization_url: string }>("/api/youtube/oauth/start?redirect_after=/settings");
      window.location.href = res.authorization_url;
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "OAuth start failed.");
    }
  };

  const handleDisconnect = async () => {
    if (!window.confirm("Disconnect your YouTube channel and revoke stored OAuth tokens?")) return;
    try {
      await api.delete("/api/youtube/disconnect");
      onToast("info", "YouTube channel disconnected.");
      await loadYt();
    } catch (err) {
      onToast("error", err instanceof Error ? err.message : "Disconnect failed.");
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink">
          Settings
        </h1>
        <p className="mt-1 text-sm text-muted">
          Connect your YouTube channel via OAuth 2.0, manage automation preferences, and inspect backend API readiness.
        </p>
      </div>

      {/* YouTube OAuth Connection */}
      <section className="card p-6 space-y-4">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-ink">YouTube Channel Connection</h2>
            <p className="text-xs text-muted mt-0.5">
              Uses official Google OAuth 2.0 with Fernet-encrypted token storage on the backend.
            </p>
          </div>
          <StatusPill status={yt?.connected ? "connected" : "pending"} />
        </div>

        {yt?.connected ? (
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-xl border border-hairline bg-elevated p-4">
            <div className="flex items-center gap-3.5">
              {yt.channel_thumbnail_url && (
                <img
                  src={yt.channel_thumbnail_url}
                  alt={yt.channel_title}
                  className="h-12 w-12 rounded-full border border-hairline object-cover"
                />
              )}
              <div>
                <div className="text-sm font-semibold text-ink">{yt.channel_title}</div>
                <div className="text-xs text-muted">
                  {yt.channel_handle || yt.channel_id} • {formatNumber(yt.subscriber_count)} subscribers • {formatNumber(yt.video_count)} videos
                </div>
              </div>
            </div>
            <button onClick={handleDisconnect} className="btn-danger !py-2 text-xs shrink-0">
              <Unlink className="h-3.5 w-3.5" /> Disconnect
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {!yt?.oauth_configured && (
              <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4 text-xs text-muted space-y-1.5 leading-relaxed">
                <div className="font-semibold text-ink flex items-center gap-1.5">
                  <AlertCircle className="h-4 w-4 text-amber-500" />
                  Google OAuth Credentials Not Configured
                </div>
                <p>{yt?.setup_instructions || config?.youtube.setup_instructions}</p>
                <p className="text-[11px] font-mono text-faint pt-1">
                  Redirect URI: {config?.youtube.oauth_redirect_uri}
                </p>
              </div>
            )}
            <button
              onClick={handleConnectYouTube}
              disabled={!yt?.oauth_configured}
              className="btn-primary"
            >
              <Link2 className="h-4 w-4" />
              Connect YouTube Channel (OAuth 2.0)
            </button>
          </div>
        )}
      </section>

      {/* Studio Preferences */}
      <form onSubmit={handleSavePrefs} className="card p-6 space-y-4">
        <h2 className="text-base font-semibold text-ink">Studio Defaults & Automation</h2>

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="label">Creator Name</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="input"
            />
          </div>
          <div>
            <label className="label">Default Caption Preset</label>
            <select
              value={defaultPreset}
              onChange={(e) => setDefaultPreset(e.target.value as CaptionPresetId)}
              className="input"
            >
              <option value="modern">Modern</option>
              <option value="minimal">Minimal</option>
              <option value="bold_viral">Bold Viral</option>
              <option value="podcast">Podcast</option>
              <option value="documentary">Documentary</option>
            </select>
          </div>
          <div>
            <label className="label">Default Upload Visibility</label>
            <select
              value={defaultPrivacy}
              onChange={(e) => setDefaultPrivacy(e.target.value as PrivacyStatus)}
              className="input"
            >
              <option value="private">Private</option>
              <option value="unlisted">Unlisted</option>
              <option value="public">Public</option>
            </select>
          </div>
        </div>

        <label className="flex items-start gap-3 rounded-xl border border-hairline bg-elevated p-4 cursor-pointer">
          <input
            type="checkbox"
            checked={autoPublish}
            onChange={(e) => setAutoPublish(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-accent"
          />
          <div className="text-xs leading-relaxed">
            <div className="font-semibold text-ink">Enable Automatic Publishing Mode</div>
            <p className="text-muted mt-0.5">
              When enabled, approved clips rendered from rights-confirmed videos are automatically queued for upload to your connected YouTube channel using your default visibility setting. Leave off for manual review before every upload.
            </p>
          </div>
        </label>

        <div className="flex justify-end">
          <button type="submit" disabled={saving} className="btn-primary">
            <Save className="h-4 w-4" />
            <span>{saving ? "Saving..." : "Save Preferences"}</span>
          </button>
        </div>
      </form>

      {/* Environment Diagnostics */}
      <section className="card p-6 space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-accent" />
          <h2 className="text-base font-semibold text-ink">System & API Diagnostics</h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-3 text-xs">
          {[
            { name: "Database Driver", value: config?.database_driver || "—", ok: true },
            { name: "FFmpeg / FFprobe", value: config?.media.ffmpeg_available ? "Available" : "Missing", ok: !!config?.media.ffmpeg_available },
            { name: "OpenCV", value: config?.media.opencv_available ? `v${config.media.opencv_version}` : "Missing", ok: !!config?.media.opencv_available },
            { name: "Whisper Engine", value: config?.ai.whisper.active_engine || "none", ok: config?.ai.whisper.active_engine !== "none" },
            { name: "Analysis Engine", value: config?.ai.analysis_engine || "—", ok: true },
            { name: "YOUTUBE_API_KEY", value: config?.youtube.discovery_api_configured ? "Configured" : "Not set", ok: !!config?.youtube.discovery_api_configured },
            { name: "GEMINI_API_KEY", value: config?.ai.gemini_configured ? "Configured" : "Not set (optional)", ok: !!config?.ai.gemini_configured },
            { name: "OPENAI_API_KEY", value: config?.ai.openai_configured ? "Configured" : "Not set (optional)", ok: !!config?.ai.openai_configured },
          ].map((row) => (
            <div key={row.name} className="flex items-center justify-between rounded-xl border border-hairline bg-elevated px-3.5 py-2.5">
              <span className="text-muted">{row.name}</span>
              <span className="flex items-center gap-1.5 font-medium text-ink">
                <CheckCircle2 className={`h-3.5 w-3.5 ${row.ok ? "text-emerald-500" : "text-amber-500"}`} />
                {row.value}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
