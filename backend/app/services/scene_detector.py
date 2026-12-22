"""OpenCV scene-cut detection and intelligent subject/face tracking for 9:16 reframing."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _load_face_cascade() -> cv2.CascadeClassifier | None:
    try:
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        cascade = cv2.CascadeClassifier(cascade_path)
        return cascade if not cascade.empty() else None
    except Exception:
        return None


def detect_scene_cuts(
    video_path: str,
    sample_fps: float = 2.0,
    histogram_threshold: float = 0.45,
) -> list[dict[str, Any]]:
    """
    Detect visual scene transitions using HSV histogram correlation differences.
    Returns list of {"timestamp": float, "score": float}.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV could not open video: {video_path}")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frame_step = max(1, int(round(fps / max(0.5, sample_fps))))
        prev_hist = None
        cuts: list[dict[str, Any]] = []
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if frame_idx % frame_step == 0:
                small = cv2.resize(frame, (320, 180))
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                hist = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
                cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

                if prev_hist is not None:
                    correlation = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)
                    diff = max(0.0, 1.0 - float(correlation))
                    if diff >= histogram_threshold:
                        ts = round(frame_idx / fps, 2)
                        # Debounce cuts closer than 1.0 second
                        if not cuts or (ts - cuts[-1]["timestamp"]) >= 1.0:
                            cuts.append({"timestamp": ts, "score": round(diff, 3)})
                prev_hist = hist
            frame_idx += 1

        return cuts
    finally:
        cap.release()


def track_subject_crop_x(
    video_path: str,
    start_seconds: float,
    end_seconds: float,
    crop_width: int,
    crop_mode: str = "auto_track",
    sample_fps: float = 2.0,
) -> tuple[int, list[tuple[float, int]]]:
    """
    Analyze frames in [start_seconds, end_seconds] to compute the optimal 9:16 horizontal crop offset.
    Uses Haar-cascade face detection first, falls back to motion/edge saliency centroid, then center.
    Returns (median_x, smoothed_trajectory [(rel_time, x_offset), ...]).
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return 0, [(0.0, 0)]

    try:
        src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        max_x = max(0, src_w - crop_width)
        center_x = max_x // 2

        if crop_mode == "center" or max_x == 0:
            return center_x, [(0.0, center_x)]

        cascade = _load_face_cascade()
        start_frame = int(max(0.0, start_seconds) * fps)
        end_frame = int(max(start_seconds + 0.1, end_seconds) * fps)
        step = max(1, int(round(fps / max(0.5, sample_fps))))

        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        raw_centers: list[tuple[float, float]] = []
        prev_gray = None

        fidx = start_frame
        while fidx <= end_frame:
            cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
            ret, frame = cap.read()
            if not ret:
                break
            rel_t = round((fidx - start_frame) / fps, 2)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            target_cx = None

            if cascade is not None:
                scale = 480.0 / float(frame.shape[1]) if frame.shape[1] > 480 else 1.0
                small_gray = cv2.resize(gray, (0, 0), fx=scale, fy=scale) if scale < 1.0 else gray
                faces = cascade.detectMultiScale(
                    small_gray,
                    scaleFactor=1.12,
                    minNeighbors=5,
                    minSize=(28, 28),
                )
                if len(faces) > 0:
                    # Track the largest prominent face (main speaker)
                    x, y, w, h = max(faces, key=lambda rect: rect[2] * rect[3])
                    target_cx = (x + w / 2.0) / scale

            if target_cx is None and crop_mode == "auto_track" and prev_gray is not None:
                # Motion energy centroid fallback when speaker faces away
                diff = cv2.absdiff(
                    cv2.GaussianBlur(gray, (21, 21), 0),
                    cv2.GaussianBlur(prev_gray, (21, 21), 0),
                )
                _, thresh = cv2.threshold(diff, 22, 255, cv2.THRESH_BINARY)
                col_energy = np.sum(thresh, axis=0)
                total_energy = float(np.sum(col_energy))
                if total_energy > 12000:
                    xs = np.arange(len(col_energy))
                    target_cx = float(np.sum(xs * col_energy) / total_energy)

            prev_gray = gray
            if target_cx is not None:
                desired_x = float(np.clip(target_cx - crop_width / 2.0, 0.0, float(max_x)))
                raw_centers.append((rel_t, desired_x))
            fidx += step

        if not raw_centers:
            return center_x, [(0.0, center_x)]

        # Exponential moving average smoothing for cinematic camera pan feel
        alpha = 0.25
        smoothed: list[tuple[float, int]] = []
        ema = raw_centers[0][1]
        for rel_t, val in raw_centers:
            ema = alpha * val + (1.0 - alpha) * ema
            smoothed.append((rel_t, int(round(np.clip(ema, 0.0, float(max_x))))))

        median_x = int(round(float(np.median([p[1] for p in smoothed]))))
        return median_x, smoothed
    finally:
        cap.release()
