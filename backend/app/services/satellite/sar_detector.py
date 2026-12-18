from __future__ import annotations

from typing import Any, Dict, Optional, Protocol
import numpy as np


class FloodDetector(Protocol):
    """Replaceable interface for SAR/ML flood water segmentation detectors."""

    name: str
    version: str

    def segment(
        self,
        post_db: np.ndarray,
        pre_db: Optional[np.ndarray],
        valid_mask: np.ndarray,
        threshold_db: Optional[float],
        delta_db: float,
    ) -> Dict[str, Any]:
        ...


def otsu_threshold(values: np.ndarray) -> float:
    """Compute Otsu bimodal threshold on finite dB backscatter values."""
    if values.size < 16:
        return -16.0
    vmin, vmax = float(np.percentile(values, 1)), float(np.percentile(values, 99))
    if vmax <= vmin:
        return -16.0
    hist, bin_edges = np.histogram(values, bins=128, range=(vmin, vmax))
    hist = hist.astype(np.float64)
    centers = (bin_edges[:-1] + bin_edges[1:]) / 2.0
    weight1 = np.cumsum(hist)
    weight2 = np.cumsum(hist[::-1])[::-1]
    mean1 = np.cumsum(hist * centers) / np.maximum(weight1, 1e-9)
    mean2 = (np.cumsum((hist * centers)[::-1]) / np.maximum(weight2[::-1], 1e-9))[::-1]
    between_var = weight1[:-1] * weight2[1:] * (mean1[:-1] - mean2[1:]) ** 2
    if between_var.size == 0:
        return -16.0
    idx = int(np.argmax(between_var))
    return float(centers[idx])


def lee_box_smooth(arr: np.ndarray, valid_mask: np.ndarray) -> np.ndarray:
    """3x3 local-mean speckle reduction preserving invalid pixels."""
    padded = np.pad(np.where(valid_mask, arr, 0.0), 1, mode="edge")
    mask_pad = np.pad(valid_mask.astype(np.float64), 1, mode="edge")
    acc = np.zeros_like(arr, dtype=np.float64)
    cnt = np.zeros_like(arr, dtype=np.float64)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            acc += padded[dy : dy + arr.shape[0], dx : dx + arr.shape[1]]
            cnt += mask_pad[dy : dy + arr.shape[0], dx : dx + arr.shape[1]]
    return np.where(cnt > 0, acc / np.maximum(cnt, 1.0), arr)


class SarBackscatterThresholdDetector:
    """
    Baseline physics-grounded Sentinel-1 SAR flood detector:
    - Converts linear backscatter to dB if needed
    - Applies 3x3 speckle smoothing
    - Uses adaptive Otsu or explicit dB threshold + optional pre-event change delta
    Replaceable by ML segmentation models implementing `FloodDetector`.
    """

    name = "SAR Backscatter Adaptive Threshold + Change Detector"
    version = "sar-otsu-v1"

    def segment(
        self,
        post_db: np.ndarray,
        pre_db: Optional[np.ndarray],
        valid_mask: np.ndarray,
        threshold_db: Optional[float],
        delta_db: float,
    ) -> Dict[str, Any]:
        smooth_post = lee_box_smooth(post_db, valid_mask)
        finite_vals = smooth_post[valid_mask & np.isfinite(smooth_post)]
        if finite_vals.size == 0:
            raise ValueError("SAR raster contains no finite valid pixels.")

        used_threshold = (
            float(threshold_db)
            if threshold_db is not None
            else min(-12.0, max(-24.0, otsu_threshold(finite_vals)))
        )
        water_mask = valid_mask & (smooth_post <= used_threshold)

        method_desc = f"Single-date SAR adaptive dB threshold ({used_threshold:.2f} dB)"
        if pre_db is not None:
            smooth_pre = lee_box_smooth(pre_db, valid_mask)
            change = smooth_post - smooth_pre
            water_mask = water_mask & (change <= delta_db)
            method_desc = (
                f"Pre/Post SAR backscatter change (post <= {used_threshold:.2f} dB and delta <= {delta_db:.2f} dB)"
            )

        if np.any(water_mask) and np.any(valid_mask & ~water_mask):
            water_mean = float(np.mean(smooth_post[water_mask]))
            dry_mean = float(np.mean(smooth_post[valid_mask & ~water_mask]))
            separation = max(0.0, dry_mean - water_mean)
            confidence = round(min(0.95, max(0.45, separation / 12.0)), 3)
        else:
            confidence = 0.5

        return {
            "mask": water_mask,
            "threshold_db": round(used_threshold, 3),
            "confidence": confidence,
            "method_desc": method_desc,
        }


def to_db(arr: np.ndarray, nodata: Optional[float]) -> tuple[np.ndarray, np.ndarray]:
    valid = np.isfinite(arr)
    if nodata is not None:
        valid = valid & (arr != nodata)
    finite = arr[valid]
    if finite.size > 0 and float(np.percentile(finite, 5)) >= 0.0:
        valid = valid & (arr > 0)
        db = np.where(valid, 10.0 * np.log10(np.maximum(arr, 1e-10)), np.nan)
        return db.astype(np.float64), valid
    return arr.astype(np.float64), valid
