import { Capacitor } from "@capacitor/core";
import { App as CapApp } from "@capacitor/app";
import { Browser } from "@capacitor/browser";
import { Camera, CameraResultType, CameraSource } from "@capacitor/camera";
import { Directory, Encoding, Filesystem } from "@capacitor/filesystem";
import { LocalNotifications } from "@capacitor/local-notifications";
import { Network } from "@capacitor/network";
import { Preferences } from "@capacitor/preferences";
import { Share } from "@capacitor/share";
import { SplashScreen } from "@capacitor/splash-screen";
import { StatusBar, Style } from "@capacitor/status-bar";

export const API_URL_STORAGE_KEY = "viralclip_api_base_url";

export function isNativePlatform(): boolean {
  return Capacitor.isNativePlatform();
}

export function isNativeAndroid(): boolean {
  return Capacitor.isNativePlatform() && Capacitor.getPlatform() === "android";
}

export function getEnvApiBaseUrl(): string {
  return ((import.meta.env.VITE_API_BASE_URL as string | undefined) || "").trim().replace(/\/$/, "");
}

export async function storageGet(key: string): Promise<string | null> {
  if (isNativePlatform()) {
    try {
      const { value } = await Preferences.get({ key });
      if (value !== null) return value;
    } catch {
      // Fall through to localStorage
    }
  }
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export async function storageSet(key: string, value: string): Promise<void> {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Ignore storage quota issues
  }
  if (isNativePlatform()) {
    try {
      await Preferences.set({ key, value });
    } catch {
      // Ignore native preference error
    }
  }
}

export async function storageRemove(key: string): Promise<void> {
  try {
    localStorage.removeItem(key);
  } catch {
    // Ignore
  }
  if (isNativePlatform()) {
    try {
      await Preferences.remove({ key });
    } catch {
      // Ignore
    }
  }
}

export function getApiBaseUrlSync(): string {
  try {
    const saved = (localStorage.getItem(API_URL_STORAGE_KEY) || "").trim().replace(/\/$/, "");
    if (saved) return saved;
  } catch {
    // Ignore
  }
  return getEnvApiBaseUrl();
}

export async function hydrateApiBaseUrl(): Promise<string> {
  const saved = await storageGet(API_URL_STORAGE_KEY);
  const cleaned = (saved || "").trim().replace(/\/$/, "");
  if (cleaned) {
    try {
      localStorage.setItem(API_URL_STORAGE_KEY, cleaned);
    } catch {
      // Ignore
    }
    return cleaned;
  }
  return getEnvApiBaseUrl();
}

export async function setApiBaseUrl(url: string): Promise<string> {
  const cleaned = url.trim().replace(/\/$/, "");
  if (!cleaned) {
    await storageRemove(API_URL_STORAGE_KEY);
    return getEnvApiBaseUrl();
  }
  if (!/^https?:\/\//i.test(cleaned)) {
    throw new Error("Backend URL must start with https:// (recommended) or http:// for emulator/dev.");
  }
  await storageSet(API_URL_STORAGE_KEY, cleaned);
  return cleaned;
}

export async function syncNativeStatusBar(theme: "light" | "dark"): Promise<void> {
  if (!isNativeAndroid()) return;
  try {
    await StatusBar.setStyle({ style: theme === "dark" ? Style.Dark : Style.Light });
    await StatusBar.setBackgroundColor({ color: theme === "dark" ? "#09090B" : "#F5F5F7" });
  } catch {
    // Ignore if unavailable on older WebView
  }
}

export async function hideNativeSplash(): Promise<void> {
  if (!isNativePlatform()) return;
  try {
    await SplashScreen.hide({ fadeOutDuration: 250 });
  } catch {
    // Ignore
  }
}

export async function subscribeNetworkStatus(
  onChange: (connected: boolean) => void
): Promise<() => void> {
  if (!isNativePlatform()) {
    onChange(typeof navigator !== "undefined" ? navigator.onLine : true);
    const up = () => onChange(true);
    const down = () => onChange(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }

  try {
    const initial = await Network.getStatus();
    onChange(initial.connected);
    const handle = await Network.addListener("networkStatusChange", (status) => {
      onChange(status.connected);
    });
    return () => {
      handle.remove();
    };
  } catch {
    return () => undefined;
  }
}

export async function registerAndroidBackHandler(
  onBack: () => boolean
): Promise<() => void> {
  if (!isNativeAndroid()) return () => undefined;
  try {
    const handle = await CapApp.addListener("backButton", ({ canGoBack }) => {
      const handled = onBack();
      if (!handled && !canGoBack) {
        CapApp.exitApp();
      }
    });
    return () => {
      handle.remove();
    };
  } catch {
    return () => undefined;
  }
}

export async function openExternalUrl(url: string): Promise<void> {
  if (isNativePlatform()) {
    try {
      await Browser.open({ url, presentationStyle: "popover" });
      return;
    } catch {
      // Fallback to standard navigation
    }
  }
  window.location.href = url;
}

export async function shareContent(title: string, text: string, url?: string): Promise<boolean> {
  if (isNativePlatform()) {
    try {
      await Share.share({ title, text, url, dialogTitle: title });
      return true;
    } catch {
      return false;
    }
  }
  if (navigator.share) {
    try {
      await navigator.share({ title, text, url });
      return true;
    } catch {
      return false;
    }
  }
  if (url && navigator.clipboard) {
    await navigator.clipboard.writeText(url);
    return true;
  }
  return false;
}

export async function saveTextFileToDevice(filename: string, content: string): Promise<string | null> {
  if (isNativePlatform()) {
    try {
      const res = await Filesystem.writeFile({
        path: `ViralClipAI/${filename}`,
        data: content,
        directory: Directory.Documents,
        encoding: Encoding.UTF8,
        recursive: true,
      });
      return res.uri;
    } catch {
      return null;
    }
  }
  return null;
}

export async function ensureNotificationPermission(): Promise<boolean> {
  if (!isNativePlatform()) return false;
  try {
    const current = await LocalNotifications.checkPermissions();
    if (current.display === "granted") return true;
    const req = await LocalNotifications.requestPermissions();
    return req.display === "granted";
  } catch {
    return false;
  }
}

export async function sendLocalNotification(title: string, body: string, id?: number): Promise<void> {
  if (!isNativePlatform()) return;
  try {
    const perms = await LocalNotifications.checkPermissions();
    if (perms.display !== "granted") return;
    await LocalNotifications.schedule({
      notifications: [
        {
          id: id ?? Math.floor(Date.now() % 2_000_000_000),
          title,
          body,
          schedule: { at: new Date(Date.now() + 250) },
          smallIcon: "ic_stat_viralclip",
        },
      ],
    });
  } catch {
    // Do not crash app on notification failure
  }
}

export async function pickVideoViaGalleryPermissionCheck(): Promise<boolean> {
  if (!isNativeAndroid()) return true;
  try {
    const perms = await Camera.checkPermissions();
    if (perms.photos === "granted" || perms.photos === "limited") return true;
    const req = await Camera.requestPermissions({ permissions: ["photos"] });
    return req.photos === "granted" || req.photos === "limited";
  } catch {
    return true; // Fallback to Android system ACTION_GET_CONTENT file picker
  }
}

export async function capturePhotoThumbnail(): Promise<string | null> {
  if (!isNativePlatform()) return null;
  try {
    const photo = await Camera.getPhoto({
      resultType: CameraResultType.DataUrl,
      source: CameraSource.Prompt,
      quality: 80,
    });
    return photo.dataUrl || null;
  } catch {
    return null;
  }
}
