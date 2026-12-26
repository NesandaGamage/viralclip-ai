# ViralClip AI — Android App Setup, Signing & Installation Guide

This guide covers building, signing, installing, and configuring the native **Capacitor 8 Android** app (`com.viralclip.ai`, v1.0.0, Android 10 / API 29+).

## 1. Architecture Overview

- The Android app wraps the existing React + TypeScript + Tailwind UI inside a native Capacitor 8 container (`frontend/android/`).
- Heavy video processing (**FFmpeg**, **OpenCV**, **Whisper AI**) runs strictly on the **remote FastAPI backend worker**, never on the smartphone.
- Native Capacitor plugins integrated:
  - `@capacitor/app` — Android hardware/gesture back navigation stack
  - `@capacitor/browser` — Chrome Custom Tab for Google OAuth 2.0
  - `@capacitor/camera` — Media/photo permissions and capture
  - `@capacitor/filesystem` — Save `.srt` / `.vtt` / `.ass` subtitle files to `Documents/ViralClipAI/`
  - `@capacitor/keyboard` — `adjustResize` keyboard layout handling
  - `@capacitor/local-notifications` — Processing & scheduled upload notifications (Android 13+ runtime permission)
  - `@capacitor/network` — Real-time offline connectivity banner & retry behavior
  - `@capacitor/preferences` — Persistent session token & Server URL storage
  - `@capacitor/share` — Native Android share sheet for Shorts links
  - `@capacitor/splash-screen` — Branded launch splash screen
  - `@capacitor/status-bar` — Adaptive light/dark status bar

## 2. Backend Connectivity (Important!)

Inside the Android app, `127.0.0.1:8000` points to the **phone itself**, NOT your computer or cloud server.

- **Android Emulator (Debug build only):** `http://10.0.2.2:8000` (allowed via `app/src/debug/res/xml/network_security_config.xml`).
- **Physical Android Phone (Production):** Deploy the backend (`backend/` + `worker`) over HTTPS (see [DEPLOYMENT.md](DEPLOYMENT.md)), then either:
  - Build with `VITE_API_BASE_URL=https://api.your-domain.com`, **OR**
  - Tap **Server** on the Sign-In screen (or **Settings → Backend Server Connectivity**) inside the installed APK and save/test `https://api.your-domain.com`.
- **Release builds enforce HTTPS** (`android:usesCleartextTraffic="false"`).
- **CORS:** The backend allows `https://localhost`, `http://localhost`, and `capacitor://localhost` by default.

## 3. Building Locally

```bash
cd frontend
npm install
VITE_API_BASE_URL=https://api.your-domain.com npm run cap:sync
cd android
./gradlew assembleDebug
```

Outputs:
- Debug APK: `frontend/android/app/build/outputs/apk/debug/app-debug.apk`
- Release APK: `frontend/android/app/build/outputs/apk/release/app-release.apk` (or `app-release-unsigned.apk` when no keystore is provided)
- Release AAB (Google Play): `frontend/android/app/build/outputs/bundle/release/app-release.aab`

## 4. Generating Your Own Release Keystore (Play Store)

Never commit keystores or passwords to GitHub! Generate a private upload keystore outside the repository:

```bash
keytool -genkeypair -v \
  -keystore ~/viralclip-upload.jks \
  -alias viralclip-upload \
  -keyalg RSA -keysize 2048 -validity 10000
```

Encode for GitHub Secrets:
```bash
base64 -w0 ~/viralclip-upload.jks
```

Add these **GitHub Repository Secrets** (`Settings → Secrets and variables → Actions`):
- `VITE_API_BASE_URL` — Deployed HTTPS backend origin
- `ANDROID_KEYSTORE_BASE64` — Base64 output of your `.jks` keystore
- `ANDROID_KEYSTORE_PASSWORD` — Keystore password
- `ANDROID_KEY_ALIAS` — Alias (e.g., `viralclip-upload`)
- `ANDROID_KEY_PASSWORD` — Key password

## 5. Installing the APK on Your Android Phone (USB or Direct Download)

**Option A — Direct Sideload:**
1. Transfer `app-release.apk` (or `app-debug.apk`) to your phone or download it from the GitHub Actions **Artifacts** tab.
2. Open the APK on your phone → allow **Install unknown apps** when prompted → tap **Install**.

**Option B — via ADB (USB Debugging):**
```bash
adb install -r frontend/android/app/build/outputs/apk/release/app-release.apk
```
