import {
  getApiBaseUrlSync,
  isNativePlatform,
  storageGet,
  storageRemove,
  storageSet,
} from "./native";
import type { AuthTokenResponse, SourceVideo } from "../types/api";

const TOKEN_KEY = "viralclip_auth_token";
const REFRESH_KEY = "viralclip_refresh_token";
const DEFAULT_TIMEOUT_MS = 25_000;
const CHUNK_TIMEOUT_MS = 120_000;
const DEFAULT_CHUNK_SIZE = 4 * 1024 * 1024; // 4 MB chunks for resilient mobile uploads

let refreshInFlight: Promise<boolean> | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function setOnUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getAuthToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}

export async function hydrateSessionTokens(): Promise<{ accessToken: string | null; refreshToken: string | null }> {
  const [a, r] = await Promise.all([storageGet(TOKEN_KEY), storageGet(REFRESH_KEY)]);
  try {
    if (a) localStorage.setItem(TOKEN_KEY, a);
    if (r) localStorage.setItem(REFRESH_KEY, r);
  } catch {
    // Ignore
  }
  return { accessToken: a, refreshToken: r };
}

export async function saveSessionTokens(accessToken: string | null, refreshToken?: string | null): Promise<void> {
  if (accessToken) {
    await storageSet(TOKEN_KEY, accessToken);
  } else {
    await storageRemove(TOKEN_KEY);
  }
  if (refreshToken !== undefined) {
    if (refreshToken) {
      await storageSet(REFRESH_KEY, refreshToken);
    } else {
      await storageRemove(REFRESH_KEY);
    }
  }
}

export function setAuthToken(token: string | null): void {
  void saveSessionTokens(token);
}

export function buildApiUrl(path: string): string {
  const base = getApiBaseUrlSync();
  if (/^https?:\/\//i.test(path)) return path;
  return `${base}${path}`;
}

export function hasBackendUrlConfigured(): boolean {
  if (!isNativePlatform()) return true;
  return Boolean(getApiBaseUrlSync());
}

export function mediaUrl(path: string): string {
  const token = getAuthToken();
  const sep = path.includes("?") ? "&" : "?";
  const base = buildApiUrl(path);
  return token ? `${base}${sep}token=${encodeURIComponent(token)}` : base;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function formatHttpError(status: number, rawDetail: string): string {
  if (rawDetail) return rawDetail;
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403)
    return "Access denied (HTTP 403). Check backend CORS origins, permissions, or proxy rules.";
  if (status === 404) return "Requested endpoint or resource was not found.";
  if (status === 413) return "File is too large for the backend upload limit.";
  if (status === 429) return "Too many requests. Please wait a moment and retry.";
  if (status === 503) return "Service or external API credential is not configured yet.";
  return `Request failed with status ${status}.`;
}

async function fetchWithTimeout(
  url: string,
  options: RequestInit,
  timeoutMs: number
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Request timed out. Check your connection and backend server.", 0);
    }
    throw new ApiError(
      hasBackendUrlConfigured()
        ? "Cannot reach backend server. Check your internet connection or Server URL in Settings."
        : "Backend server URL is not configured for this Android app. Set your HTTPS backend URL first.",
      0
    );
  } finally {
    clearTimeout(timer);
  }
}

async function tryRefreshAccessToken(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;

  const rt = getRefreshToken();
  if (!rt) return false;

  refreshInFlight = (async () => {
    try {
      const resp = await fetchWithTimeout(
        buildApiUrl("/api/auth/refresh"),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            refresh_token: rt,
            device_name: isNativePlatform() ? "ViralClip Android" : "Web Browser",
          }),
        },
        15_000
      );
      if (!resp.ok) {
        await saveSessionTokens(null, null);
        return false;
      }
      const data = (await resp.json()) as AuthTokenResponse;
      if (!data.access_token) return false;
      await saveSessionTokens(data.access_token, data.refresh_token ?? rt);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  internalRetried = false,
  timeoutMs = DEFAULT_TIMEOUT_MS
): Promise<T> {
  if (isNativePlatform() && !getApiBaseUrlSync()) {
    throw new ApiError(
      "No backend server URL configured. Enter your deployed HTTPS backend URL in Server Connection settings.",
      0
    );
  }

  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetchWithTimeout(buildApiUrl(path), { ...options, headers }, timeoutMs);

  // Automatic single-flight token refresh on 401 for non-auth endpoints
  if (
    resp.status === 401 &&
    !internalRetried &&
    !path.startsWith("/api/auth/login") &&
    !path.startsWith("/api/auth/register") &&
    !path.startsWith("/api/auth/refresh")
  ) {
    const refreshed = await tryRefreshAccessToken();
    if (refreshed) {
      return apiRequest<T>(path, options, true, timeoutMs);
    }
    unauthorizedHandler?.();
  }

  if (resp.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  const ct = resp.headers.get("content-type") || "";
  if (ct.includes("application/json")) {
    data = await resp.json();
  } else {
    data = await resp.text();
  }

  if (!resp.ok) {
    const rawDetail =
      typeof data === "object" && data !== null && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : "";
    throw new ApiError(formatHttpError(resp.status, rawDetail), resp.status);
  }

  return data as T;
}

export async function testBackendHealth(urlOverride?: string): Promise<{ ok: boolean; detail: string }> {
  const base = (urlOverride ?? getApiBaseUrlSync()).trim().replace(/\/$/, "");
  if (!base && isNativePlatform()) {
    return { ok: false, detail: "Enter your backend HTTPS URL first." };
  }
  try {
    const resp = await fetchWithTimeout(`${base}/health`, { method: "GET" }, 10_000);
    if (!resp.ok) return { ok: false, detail: `Backend returned HTTP ${resp.status}.` };
    return { ok: true, detail: "Connected to ViralClip AI backend." };
  } catch (err) {
    return { ok: false, detail: err instanceof Error ? err.message : "Connection failed." };
  }
}

interface ResumableStatus {
  session_id: string;
  status: string;
  total_size_bytes: number;
  chunk_size_bytes: number;
  received_bytes: number;
  next_chunk_index: number;
  progress_percent: number;
}

export async function uploadVideoResumable(
  file: File,
  options: {
    title?: string;
    discoveredVideoId?: string;
    onProgress?: (percent: number, sentBytes: number, totalBytes: number) => void;
    signal?: AbortSignal;
  } = {}
): Promise<SourceVideo> {
  const chunkSize = DEFAULT_CHUNK_SIZE;
  const initRes = await apiRequest<ResumableStatus>("/api/videos/upload/init", {
    method: "POST",
    body: JSON.stringify({
      filename: file.name,
      title: options.title || file.name.replace(/\.[^.]+$/, ""),
      total_size_bytes: file.size,
      chunk_size_bytes: chunkSize,
      discovered_video_id: options.discoveredVideoId || "",
    }),
  });

  const totalChunks = Math.ceil(file.size / initRes.chunk_size_bytes);
  let sentBytes = initRes.received_bytes;
  options.onProgress?.(0, sentBytes, file.size);

  for (let idx = initRes.next_chunk_index; idx < totalChunks; idx += 1) {
    if (options.signal?.aborted) {
      throw new ApiError("Upload canceled.", 0);
    }
    const start = idx * initRes.chunk_size_bytes;
    const end = Math.min(file.size, start + initRes.chunk_size_bytes);
    const slice = file.slice(start, end);

    let uploaded = false;
    let lastError: unknown = null;
    for (let attempt = 1; attempt <= 4; attempt += 1) {
      try {
        const res = await apiRequest<ResumableStatus>(
          `/api/videos/upload/${initRes.session_id}/chunk?chunk_index=${idx}`,
          {
            method: "PUT",
            headers: { "Content-Type": "application/octet-stream" },
            body: slice,
          },
          false,
          CHUNK_TIMEOUT_MS
        );
        sentBytes = res.received_bytes;
        options.onProgress?.(res.progress_percent, sentBytes, file.size);
        uploaded = true;
        break;
      } catch (err) {
        lastError = err;
        if (err instanceof ApiError && err.status >= 400 && err.status < 500 && err.status !== 408 && err.status !== 429) {
          throw err;
        }
        await new Promise((r) => setTimeout(r, Math.min(8000, 1000 * 2 ** (attempt - 1))));
      }
    }
    if (!uploaded) {
      throw lastError instanceof Error ? lastError : new ApiError("Chunk upload failed after retries.", 0);
    }
  }

  return apiRequest<SourceVideo>(
    `/api/videos/upload/${initRes.session_id}/complete`,
    { method: "POST" },
    false,
    60_000
  );
}

export const api = {
  get: <T>(path: string) => apiRequest<T>(path, { method: "GET" }),
  post: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, {
      method: "POST",
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    }),
  put: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, {
      method: "PUT",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  patch: <T>(path: string, body?: unknown) =>
    apiRequest<T>(path, {
      method: "PATCH",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  delete: <T>(path: string) => apiRequest<T>(path, { method: "DELETE" }),
};
