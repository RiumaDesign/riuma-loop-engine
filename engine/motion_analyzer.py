"""
Motion Analyzer: Optical Flow, Movement Intensity, and Direction Continuity
"""
import cv2
import numpy as np
from typing import Tuple, Dict, Any

class MotionAnalyzer:
    @staticmethod
    def calculate_optical_flow(prev_gray: np.ndarray, curr_gray: np.ndarray) -> Tuple[np.ndarray, float, float]:
        """
        Computes dense optical flow using Gunner Farneback's algorithm.
        Returns:
            flow: (H, W, 2) flow vectors
            avg_magnitude: Mean speed of pixel movement
            dominant_angle: Dominant motion angle in radians
        """
        # Downscale for performance if image is large
        h, w = prev_gray.shape[:2]
        scale = min(1.0, 360.0 / max(h, w))
        if scale < 1.0:
            small_prev = cv2.resize(prev_gray, (0, 0), fx=scale, fy=scale)
            small_curr = cv2.resize(curr_gray, (0, 0), fx=scale, fy=scale)
        else:
            small_prev = prev_gray
            small_curr = curr_gray

        flow = cv2.calcOpticalFlowFarneback(
            small_prev, small_curr, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0
        )
        
        mag, ang = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        avg_mag = float(np.mean(mag))
        
        # Weighted dominant angle by magnitude
        weights = mag / (np.sum(mag) + 1e-6)
        sin_sum = np.sum(weights * np.sin(ang))
        cos_sum = np.sum(weights * np.cos(ang))
        dom_angle = float(np.arctan2(sin_sum, cos_sum))
        
        return flow, avg_mag, dom_angle

    @staticmethod
    def evaluate_motion_continuity(
        flow_end: np.ndarray, flow_start: np.ndarray
    ) -> float:
        """
        Measures continuity between movement vector fields at end and start.
        Returns score from 0.0 to 100.0%.
        """
        if flow_end is None or flow_start is None:
            return 80.0
            
        # Resize to matching resolution if needed
        if flow_end.shape != flow_start.shape:
            flow_start = cv2.resize(flow_start, (flow_end.shape[1], flow_end.shape[0]))
            
        # Normalize vectors
        u1, v1 = flow_end[..., 0], flow_end[..., 1]
        u2, v2 = flow_start[..., 0], flow_start[..., 1]
        
        norm1 = np.sqrt(u1**2 + v1**2) + 1e-6
        norm2 = np.sqrt(u2**2 + v2**2) + 1e-6
        
        # Cosine similarity of direction
        cos_sim = (u1 * u2 + v1 * v2) / (norm1 * norm2)
        mean_cos = float(np.mean(cos_sim))
        
        # Magnitude ratio similarity
        mag_diff = np.abs(norm1 - norm2) / (norm1 + norm2 + 1e-6)
        mean_mag_sim = 1.0 - float(np.mean(mag_diff))
        
        # Continuity score: blend of direction alignment and magnitude match
        # If motion is nearly zero everywhere (static scene), continuity is high
        avg_overall_motion = float(np.mean(norm1 + norm2))
        if avg_overall_motion < 0.5:
            # Low motion scenes are very continuous
            score = 95.0 + min(5.0, (1.0 - avg_overall_motion) * 5.0)
        else:
            raw_score = 0.6 * ((mean_cos + 1.0) / 2.0) + 0.4 * max(0.0, mean_mag_sim)
            score = float(np.clip(raw_score * 100.0, 0.0, 100.0))
            
        return round(score, 2)
