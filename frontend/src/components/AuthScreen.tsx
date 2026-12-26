import React, { useState } from "react";
import { ArrowRight, CheckCircle2, Film, Moon, Server, Sun } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { testBackendHealth } from "../lib/api";
import { getApiBaseUrlSync, isNativePlatform, setApiBaseUrl } from "../lib/native";
import { useTheme } from "../lib/theme";

export const AuthScreen: React.FC = () => {
  const { login, register, config, refreshConfig } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isNative = isNativePlatform();
  const [showServerConfig, setShowServerConfig] = useState(isNative && !getApiBaseUrlSync());
  const [serverUrl, setServerUrl] = useState(getApiBaseUrlSync());
  const [serverMsg, setServerMsg] = useState("");
  const [serverOk, setServerOk] = useState<boolean | null>(null);
  const [testingServer, setTestingServer] = useState(false);

  const handleSaveServer = async () => {
    setTestingServer(true);
    setServerMsg("");
    setServerOk(null);
    try {
      const cleaned = await setApiBaseUrl(serverUrl);
      setServerUrl(cleaned);
      const res = await testBackendHealth(cleaned);
      setServerOk(res.ok);
      setServerMsg(res.detail);
      if (res.ok) await refreshConfig();
    } catch (err) {
      setServerOk(false);
      setServerMsg(err instanceof Error ? err.message : "Invalid server URL.");
    } finally {
      setTestingServer(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (isNative && !getApiBaseUrlSync()) {
      setShowServerConfig(true);
      setError("Please configure and test your HTTPS backend URL first.");
      return;
    }
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, password, fullName || "Creator");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col safe-pt safe-pb overflow-x-hidden">
      <header className="flex items-center justify-between px-5 sm:px-6 py-4 max-w-6xl w-full mx-auto">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-xl bg-accent flex items-center justify-center text-white shadow-sm">
            <Film className="h-5 w-5" />
          </div>
          <div>
            <span className="text-base font-semibold tracking-tight text-ink">ViralClip AI</span>
            <span className="block text-[11px] text-faint -mt-0.5">Shorts Studio</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowServerConfig((v) => !v)}
            className="btn-secondary !px-3 !py-2 text-xs"
            aria-label="Configure backend server URL"
          >
            <Server className="h-4 w-4" />
            <span className="hidden sm:inline">Server</span>
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            className="btn-secondary !px-3 !py-2"
            aria-label="Toggle color theme"
          >
            {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-6 sm:py-10">
        <div className="w-full max-w-5xl grid lg:grid-cols-2 gap-8 lg:gap-16 items-center">
          <div className="space-y-5">
            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-semibold tracking-tight text-ink leading-[1.08]">
              Turn long-form moments into high-retention Shorts.
            </h1>
            <p className="text-sm sm:text-base text-muted leading-relaxed max-w-lg">
              Discover weekly breakout topics, transcribe authorised footage with Whisper AI,
              auto-reframe to 9:16 with animated captions, and publish straight to your connected YouTube channel.
            </p>
            <div className="grid sm:grid-cols-2 gap-2.5 pt-1 text-sm text-ink">
              {[
                "7-day viral potential scoring",
                "Whisper word-level captions",
                "FFmpeg 1080×1920 reframing",
                "Official YouTube OAuth 2.0",
              ].map((item) => (
                <div key={item} className="flex items-center gap-2 text-muted text-xs sm:text-sm">
                  <CheckCircle2 className="h-4 w-4 text-accent shrink-0" />
                  <span>{item}</span>
                </div>
              ))}
            </div>
            {config && (
              <div className="pt-1 flex flex-wrap gap-2 text-xs text-faint">
                <span className="rounded-full border border-hairline bg-surface px-3 py-1">
                  FFmpeg {config.media.ffmpeg_available ? "Ready" : "Missing"}
                </span>
                <span className="rounded-full border border-hairline bg-surface px-3 py-1">
                  OpenCV {config.media.opencv_available ? config.media.opencv_version : "Missing"}
                </span>
                <span className="rounded-full border border-hairline bg-surface px-3 py-1">
                  DB: {config.database_driver}
                </span>
              </div>
            )}
          </div>

          <div className="space-y-4 max-w-md w-full mx-auto">
            {showServerConfig && (
              <div className="card p-5 space-y-3 border-accent/30">
                <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <Server className="h-4 w-4 text-accent" />
                  <span>Backend Server Connection</span>
                </div>
                <p className="text-[11px] text-muted leading-relaxed">
                  {isNative
                    ? "Enter your deployed HTTPS API URL (e.g., https://api.yourdomain.com). For Android emulator dev, use http://10.0.2.2:8000."
                    : "Leave blank to use the local Vite proxy (/api), or enter a remote HTTPS backend URL."}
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
                    onClick={handleSaveServer}
                    className="btn-secondary !py-2 text-xs shrink-0"
                  >
                    {testingServer ? "Testing..." : "Save & Test"}
                  </button>
                </div>
                {serverMsg && (
                  <p
                    className={`text-[11px] ${
                      serverOk ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"
                    }`}
                  >
                    {serverMsg}
                  </p>
                )}
              </div>
            )}

            <div className="card p-6 sm:p-8 shadow-elevated">
              <div className="flex rounded-xl bg-subtle p-1 mb-6">
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError("");
                  }}
                  className={`flex-1 rounded-lg py-2.5 text-sm font-medium transition-all ${
                    mode === "register" ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
                  }`}
                >
                  Create Account
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("login");
                    setError("");
                  }}
                  className={`flex-1 rounded-lg py-2.5 text-sm font-medium transition-all ${
                    mode === "login" ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"
                  }`}
                >
                  Sign In
                </button>
              </div>

              <form onSubmit={handleSubmit} className="space-y-4">
                {mode === "register" && (
                  <div>
                    <label htmlFor="auth-name" className="label">
                      Creator Name
                    </label>
                    <input
                      id="auth-name"
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Alex Morgan"
                      className="input"
                    />
                  </div>
                )}

                <div>
                  <label htmlFor="auth-email" className="label">
                    Email Address
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@studio.com"
                    className="input"
                  />
                </div>

                <div>
                  <label htmlFor="auth-password" className="label">
                    Password
                  </label>
                  <input
                    id="auth-password"
                    type="password"
                    required
                    minLength={mode === "register" ? 8 : 1}
                    autoComplete={mode === "register" ? "new-password" : "current-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={mode === "register" ? "Minimum 8 characters" : "Enter your password"}
                    className="input"
                  />
                </div>

                {error && (
                  <div className="rounded-xl border border-red-500/25 bg-red-500/10 px-3.5 py-2.5 text-xs text-red-600 dark:text-red-400">
                    {error}
                  </div>
                )}

                <button type="submit" disabled={submitting} className="btn-primary w-full py-3 mt-2">
                  <span>{submitting ? "Please wait..." : mode === "register" ? "Launch Studio" : "Sign In"}</span>
                  {!submitting && <ArrowRight className="h-4 w-4" />}
                </button>
              </form>

              <p className="mt-5 text-[11px] text-center text-faint leading-relaxed">
                OAuth secrets stay strictly on your backend. Rotating refresh tokens keep your mobile session signed in securely.
              </p>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};
