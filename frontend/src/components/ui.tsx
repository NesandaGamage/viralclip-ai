import React from "react";
import { X, AlertCircle, CheckCircle2, Info, AlertTriangle } from "lucide-react";
import { scoreTone } from "../lib/format";

export const StatCard: React.FC<{
  label: string;
  value: string | number;
  hint?: string;
  icon?: React.ReactNode;
}> = ({ label, value, hint, icon }) => (
  <div className="card p-5 flex flex-col justify-between gap-3">
    <div className="flex items-center justify-between gap-2">
      <span className="text-xs font-medium text-muted tracking-wide uppercase">{label}</span>
      {icon && <span className="text-faint">{icon}</span>}
    </div>
    <div>
      <div className="text-2xl sm:text-3xl font-semibold tracking-tight text-ink tabular-nums">
        {value}
      </div>
      {hint && <p className="mt-1 text-xs text-faint">{hint}</p>}
    </div>
  </div>
);

export const StatusPill: React.FC<{ status: string }> = ({ status }) => {
  const s = (status || "").toLowerCase();
  let cls = "bg-subtle text-muted border-hairline";
  if (["rendered", "uploaded", "completed", "analyzed", "ready", "success", "connected", "approved"].includes(s)) {
    cls = "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20";
  } else if (["running", "rendering", "uploading", "transcribing", "analyzing", "queued", "pending"].includes(s)) {
    cls = "bg-accent-soft text-accent border-accent/20";
  } else if (["scheduled", "warning", "candidate"].includes(s)) {
    cls = "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20";
  } else if (["failed", "error", "canceled"].includes(s)) {
    cls = "bg-red-500/10 text-red-700 dark:text-red-400 border-red-500/20";
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${cls}`}>
      {s.replace(/_/g, " ")}
    </span>
  );
};

export const ViralScoreBadge: React.FC<{ score: number; label?: string }> = ({ score, label }) => (
  <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold tabular-nums ${scoreTone(score)}`}>
    <span>{Math.round(score)}</span>
    <span className="opacity-70 font-normal">{label || "/100"}</span>
  </span>
);

export const ProgressBar: React.FC<{ value: number; className?: string }> = ({ value, className = "" }) => {
  const pct = Math.max(0, Math.min(100, value));
  return (
    <div className={`h-1.5 w-full overflow-hidden rounded-full bg-subtle ${className}`}>
      <div
        className="h-full rounded-full bg-accent transition-all duration-300"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
};

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="card p-10 text-center flex flex-col items-center justify-center">
    <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-subtle text-muted">
      {icon}
    </div>
    <h3 className="text-base font-semibold text-ink">{title}</h3>
    <p className="mt-1.5 max-w-md text-sm text-muted leading-relaxed">{description}</p>
    {action && <div className="mt-5">{action}</div>}
  </div>
);

export const Modal: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  maxWidth?: string;
  children: React.ReactNode;
}> = ({ open, onClose, title, subtitle, maxWidth = "max-w-lg", children }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/45 backdrop-blur-sm" onClick={onClose} />
      <div className={`relative z-10 w-full ${maxWidth} max-h-[90vh] overflow-y-auto card p-6 shadow-elevated animate-view`}>
        <div className="flex items-start justify-between gap-4 mb-5">
          <div>
            <h2 className="text-lg font-semibold text-ink tracking-tight">{title}</h2>
            {subtitle && <p className="mt-1 text-xs text-muted">{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-muted hover:bg-subtle hover:text-ink transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
};

export interface ToastItem {
  id: string;
  type: "success" | "error" | "info" | "warning";
  message: string;
}

export const ToastContainer: React.FC<{
  toasts: ToastItem[];
  onDismiss: (id: string) => void;
}> = ({ toasts, onDismiss }) => {
  if (!toasts.length) return null;
  return (
    <div className="fixed bottom-20 lg:bottom-5 right-4 z-[60] flex flex-col gap-2 max-w-sm w-full pointer-events-none">
      {toasts.map((t) => {
        const icon =
          t.type === "success" ? (
            <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
          ) : t.type === "error" ? (
            <AlertCircle className="h-4 w-4 text-red-500 shrink-0" />
          ) : t.type === "warning" ? (
            <AlertTriangle className="h-4 w-4 text-amber-500 shrink-0" />
          ) : (
            <Info className="h-4 w-4 text-accent shrink-0" />
          );
        return (
          <div
            key={t.id}
            className="pointer-events-auto card p-3.5 shadow-elevated flex items-start gap-2.5 animate-view"
          >
            {icon}
            <p className="text-xs text-ink leading-relaxed flex-1">{t.message}</p>
            <button
              onClick={() => onDismiss(t.id)}
              className="text-faint hover:text-ink transition-colors"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
};
