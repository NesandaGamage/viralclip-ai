import React, { useState } from "react";
import { ArrowRight, CheckCircle2, Film, Moon, Sun } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../lib/theme";

export const AuthScreen: React.FC = () => {
  const { login, register, config } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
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
    <div className="min-h-screen bg-canvas flex flex-col">
      <header className="flex items-center justify-between px-6 py-5 max-w-6xl w-full mx-auto">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-xl bg-accent flex items-center justify-center text-white shadow-sm">
            <Film className="h-5 w-5" />
          </div>
          <div>
            <span className="text-base font-semibold tracking-tight text-ink">ViralClip AI</span>
            <span className="block text-[11px] text-faint -mt-0.5">Shorts Studio</span>
          </div>
        </div>
        <button
          onClick={toggleTheme}
          className="btn-secondary !px-3 !py-2"
          aria-label="Toggle color theme"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 py-10">
        <div className="w-full max-w-5xl grid lg:grid-cols-2 gap-10 lg:gap-16 items-center">
          <div className="space-y-6">
            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-semibold tracking-tight text-ink leading-[1.08]">
              Turn long-form moments into high-retention Shorts.
            </h1>
            <p className="text-base text-muted leading-relaxed max-w-lg">
              Discover weekly breakout topics, transcribe authorised footage with Whisper AI,
              auto-reframe to 9:16 with animated captions, and publish straight to your connected YouTube channel.
            </p>
            <div className="grid sm:grid-cols-2 gap-3 pt-2 text-sm text-ink">
              {[
                "7-day viral potential scoring",
                "Whisper word-level captions",
                "FFmpeg 1080×1920 reframing",
                "Official YouTube OAuth 2.0",
              ].map((item) => (
                <div key={item} className="flex items-center gap-2 text-muted">
                  <CheckCircle2 className="h-4 w-4 text-accent shrink-0" />
                  <span>{item}</span>
                </div>
              ))}
            </div>
            {config && (
              <div className="pt-2 flex flex-wrap gap-2 text-xs text-faint">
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

          <div className="card p-7 sm:p-8 shadow-elevated max-w-md w-full mx-auto">
            <div className="flex rounded-xl bg-subtle p-1 mb-6">
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError("");
                }}
                className={`flex-1 rounded-lg py-2 text-sm font-medium transition-all ${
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
                className={`flex-1 rounded-lg py-2 text-sm font-medium transition-all ${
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
              Your workspace stores OAuth credentials encrypted at rest. API keys never leave the backend server.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
};
