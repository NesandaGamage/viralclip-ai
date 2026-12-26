import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Bell,
  CheckCircle2,
  Link2,
  Save,
  Server,
  ShieldCheck,
  Unlink,
} from "lucide-react";
import { api, testBackendHealth } from "../lib/api";
import { formatNumber } from "../lib/format";
import {
  ensureNotificationPermission,
  getApiBaseUrlSync,
  isNativePlatform,
  openExternalUrl,
  setApiBaseUrl,
} from "../lib/native";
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

  const [serverUrl, setServerUrl] = useState(getApiBaseUrlSync());
  const [testingServer, setTestingServer] = useState(false);
  const [serverStatus, setServerStatus] = useState<{ ok: boolean; detail: string } | null>(null);

  const loadYt = useCallback(async () => {
    try {
      const status = await api.get<YouTubeConnection>("/api/youtube/status");
      setYt(status);
    } catch {
      // Ignore
    }
  }, []);

  useEffect(() => {
    void loadYt();
    void refreshConfig();
    const params = new URLSearchParams(window.location.search);
    if (params.get("youtube_connected") === "1") {
      onToast("success", "YouTube channel connected securely via OAuth 2.0.");
      window.history.replaceState({}, "", window.location.pathname);
    } else if (params.get("youtube_error")) {
      onToast("error", `YouTube OAuth error: ${params.get("youtube_error")}`);
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [loadYt, refreshConfig, onToast]);

  const handleSaveServer = async () => {
    setTestingServer(true);
    setServerStatus(null);
    try {
      const cleaned = await setApiBaseUrl(serverUrl);
      setServerUrl(cleaned);
      const res = await testBackendHealth(cleaned);
      setServerStatus(res);
      if (res.ok) {
        onToast("success", "Backend server URL saved and verified.");
        await refreshConfig();
        await loadYt();
      } else {
        onToast("warning", res.detail);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Invalid server URL.";
      setServerStatus({ ok: false, detail: msg });
      onToast("error", msg);
    } finally {
      setTestingServer(false);
    }
  };

  const handleEnableNotifications = async () => {
    const granted = await ensureNotificationPermission();
    onToast(
      granted ? "success" : "warning",
      granted
        ? "Notifications enabled for completed renders and scheduled uploads."
        : isNativePlatform()
        ? "Notification permission was denied. You can enable it in Android App Settings."
        : "Local native notifications are available inside the Android app."
    );
  };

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
      await openExternalUrl(res.authorization_url);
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
          Configure backend connectivity, YouTube OAuth 2.0, Android notifications, and automation preferences.
        </p>
      </div>

      {/* Backend Connectivity */}
      <section className="card p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Server className="h-4 w-4 text-accent" />
          <h2 className="text-base font-semibold text-ink">Backend Server Connectivity</h2>
        </div>
        <p className="text-xs text-muted leading-relaxed">
          {isNativePlatform()
            ? "Android builds require a reachable HTTPS backend URL (e.g., https://api.yourdomain.com). For Android emulator testing, use http://10.0.2.2:8000 (with cleartext dev build). Never use 127.0.0.1 inside the APK."
            : "Leave empty on desktop web to use the Vite dev proxy (/api), or specify your deployed HTTPS API origin."}
        </p>
        <div className="flex flex-col sm:flex-row gap-2">
          <input
            type="url"
            value={serverUrl}
            onChange={(e) => setServerUrl(e.target.value)}
            placeholder="https://api.your-domain.com"
            className="input flex-1"
          />
          <button
            type="button"
            disabled={testingServer}
            onClick={() => void handleSaveServer()}
            className="btn-primary text-xs shrink-0"
          >
            {testingServer ? "Testing..." : "Save & Test"}
          </button>
        </div>
        {serverStatus && (
          <p
            className={`text-xs ${
              serverStatus.ok ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"
            }`}
          >
            {serverStatus.detail}
          </p>
        )}
      </section>

      {/* YouTube OAuth Connection */}
      <section className="card p-5 sm:p-6 space-y-4">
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
            <div className="flex items-center gap-3.5 min-w-0">
              {yt.channel_thumbnail_url && (
                <img
                  src={yt.channel_thumbnail_url}
                  alt={yt.channel_title}
                  className="h-12 w-12 rounded-full border border-hairline object-cover shrink-0"
                />
              )}
              <div className="min-w-0">
                <div className="text-sm font-semibold text-ink truncate">{yt.channel_title}</div>
                <div className="text-xs text-muted truncate">
                  {yt.channel_handle || yt.channel_id} • {formatNumber(yt.subscriber_count)} subscribers • {formatNumber(yt.video_count)} videos
                </div>
              </div>
            </div>
            <button onClick={() => void handleDisconnect()} className="btn-danger !py-2 text-xs shrink-0">
              <Unlink className="h-3.5 w-3.5" /> Disconnect
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {!yt?.oauth_configured && (
              <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-4 text-xs text-muted space-y-1.5 leading-relaxed">
                <div className="font-semibold text-ink flex items-center gap-1.5">
                  <AlertCircle className="h-4 w-4 text-amber-500 shrink-0" />
                  Google OAuth Credentials Not Configured
                </div>
                <p>{yt?.setup_instructions || config?.youtube.setup_instructions}</p>
                <p className="text-[11px] font-mono text-faint pt-1 break-all">
                  Redirect URI: {config?.youtube.oauth_redirect_uri}
                </p>
              </div>
            )}
            <button
              onClick={() => void handleConnectYouTube()}
              disabled={!yt?.oauth_configured}
              className="btn-primary"
            >
              <Link2 className="h-4 w-4" />
              Connect YouTube Channel (OAuth 2.0)
            </button>
          </div>
        )}
      </section>

      {/* Mobile Notifications */}
      <section className="card p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-base font-semibold text-ink">
            <Bell className="h-4 w-4 text-accent" />
            <span>Device Notifications</span>
          </div>
          <p className="text-xs text-muted">
            Get notified on Android 13+ when AI clip processing finishes or Shorts are scheduled.
          </p>
        </div>
        <button type="button" onClick={() => void handleEnableNotifications()} className="btn-secondary text-xs shrink-0">
          Request Permission
        </button>
      </section>

      {/* Studio Preferences */}
      <form onSubmit={handleSavePrefs} className="card p-5 sm:p-6 space-y-4">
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
      <section className="card p-5 sm:p-6 space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-accent" />
          <h2 className="text-base font-semibold text-ink">System & API Diagnostics</h2>
        </div>
        <div className="grid sm:grid-cols-2 gap-3 text-xs">
          {[
            { name: "Database Driver", value: config?.database_driver || "—", ok: !!config },
            { name: "FFmpeg / FFprobe", value: config?.media.ffmpeg_available ? "Available" : "Missing", ok: !!config?.media.ffmpeg_available },
            { name: "OpenCV", value: config?.media.opencv_available ? `v${config.media.opencv_version}` : "Missing", ok: !!config?.media.opencv_available },
            { name: "Whisper Engine", value: config?.ai.whisper.active_engine || "none", ok: !!config && config.ai.whisper.active_engine !== "none" },
            { name: "Analysis Engine", value: config?.ai.analysis_engine || "—", ok: !!config },
            { name: "YOUTUBE_API_KEY", value: config?.youtube.discovery_api_configured ? "Configured" : "Not set", ok: !!config?.youtube.discovery_api_configured },
            { name: "GEMINI_API_KEY", value: config?.ai.gemini_configured ? "Configured" : "Not set (optional)", ok: !!config?.ai.gemini_configured },
            { name: "OPENAI_API_KEY", value: config?.ai.openai_configured ? "Configured" : "Not set (optional)", ok: !!config?.ai.openai_configured },
          ].map((row) => (
            <div key={row.name} className="flex items-center justify-between gap-2 rounded-xl border border-hairline bg-elevated px-3.5 py-2.5">
              <span className="text-muted">{row.name}</span>
              <span className="flex items-center gap-1.5 font-medium text-ink">
                <CheckCircle2 className={`h-3.5 w-3.5 shrink-0 ${row.ok ? "text-emerald-500" : "text-amber-500"}`} />
                {row.value}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
