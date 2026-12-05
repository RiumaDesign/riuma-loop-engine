"""
Video Analyzer: Comprehensive visual, temporal, and structural analysis
"""
import json
import subprocess
import cv2
import numpy as np
from pathlib import Path
from typing import Dict, Any, List, Tuple
from engine.config import VideoAnalysisResult, LoopMode
from engine.hardware import detect_ffprobe, detect_ffmpeg
from engine.motion_analyzer import MotionAnalyzer

class VideoAnalyzer:
    def __init__(self, video_path: str):
        self.video_path = str(Path(video_path).resolve())
        self.ffprobe_bin = detect_ffprobe()
        self.ffmpeg_bin = detect_ffmpeg()

    def get_stream_metadata(self) -> Dict[str, Any]:
        """Runs ffprobe to retrieve container, video, and audio stream data."""
        cmd = [
            self.ffprobe_bin,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            self.video_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"ffprobe failed to analyze {self.video_path}: {res.stderr}")
        return json.loads(res.stdout)

    def analyze(self) -> VideoAnalysisResult:
        meta = self.get_stream_metadata()
        video_stream = None
        has_audio = False
        
        for stream in meta.get("streams", []):
            codec_type = stream.get("codec_type")
            if codec_type == "video" and not video_stream:
                video_stream = stream
            elif codec_type == "audio":
                has_audio = True

        if not video_stream:
            raise ValueError(f"No video stream found in {self.video_path}")

        format_info = meta.get("format", {})
        duration = float(format_info.get("duration", video_stream.get("duration", 0.0)))
        bitrate_kbps = float(format_info.get("bit_rate", 0)) / 1000.0

        # Parse FPS
        fps_str = video_stream.get("r_frame_rate", "30/1")
        if "/" in fps_str:
            num, den = fps_str.split("/")
            fps = float(num) / max(float(den), 1.0)
        else:
            fps = float(fps_str)
            
        width = int(video_stream.get("width", 1920))
        height = int(video_stream.get("height", 1080))
        codec = video_stream.get("codec_name", "h264")
        total_frames = int(video_stream.get("nb_frames", round(duration * fps)))

        # Visual sampling for motion, brightness, contrast, scene changes
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video file with OpenCV: {self.video_path}")

        sample_count = min(120, max(24, int(duration * 6))) # sample ~6 frames per second
        step = max(1, total_frames // sample_count)
        
        brightness_list: List[float] = []
        contrast_list: List[float] = []
        motion_mags: List[float] = []
        scene_changes = 0
        
        prev_gray = None
        prev_hsv_hist = None
        
        for i in range(0, total_frames, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            ret, frame = cap.read()
            if not ret or frame is None:
                break
                
            # Resize for fast metric computation
            h, w = frame.shape[:2]
            scale = min(1.0, 320.0 / max(h, w))
            small = cv2.resize(frame, (0, 0), fx=scale, fy=scale)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            
            # Brightness (mean pixel luminance) & Contrast (std deviation)
            b_val = float(np.mean(gray))
            c_val = float(np.std(gray))
            brightness_list.append(b_val)
            contrast_list.append(c_val)
            
            # HSV Color Histogram for scene cut detection
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
            
            if prev_hsv_hist is not None:
                hist_sim = cv2.compareHist(prev_hsv_hist, hist, cv2.HISTCMP_CORREL)
                if hist_sim < 0.45: # significant jump -> scene change
                    scene_changes += 1
            prev_hsv_hist = hist
            
            # Motion flow
            if prev_gray is not None:
                _, mag, _ = MotionAnalyzer.calculate_optical_flow(prev_gray, gray)
                motion_mags.append(mag)
            prev_gray = gray

        cap.release()

        avg_brightness = float(np.mean(brightness_list)) if brightness_list else 128.0
        b_std = float(np.std(brightness_list)) if brightness_list else 0.0
        # Stability: 1.0 means perfectly stable brightness
        brightness_stability = max(0.0, min(1.0, 1.0 - (b_std / (avg_brightness + 1e-4))))
        
        avg_contrast = float(np.mean(contrast_list)) if contrast_list else 50.0
        avg_motion = float(np.mean(motion_mags)) if motion_mags else 0.5
        
        # Normalize motion intensity to 0..1 scale (5.0 px/frame is considered fast)
        norm_motion = float(np.clip(avg_motion / 4.0, 0.0, 1.0))

        # Determine loop suitability and recommended mode
        # High motion with direction -> Crossfade/Hybrid; Low motion -> Crossfade; Abstract oscillation -> Ping-Pong
        suitability = 100.0
        if scene_changes > 0:
            suitability -= scene_changes * 25.0
        if brightness_stability < 0.8:
            suitability -= (0.8 - brightness_stability) * 30.0
        if norm_motion > 0.7:
            suitability -= 10.0 # Fast erratic motion is harder to loop
        suitability = float(np.clip(suitability, 10.0, 99.0))

        if norm_motion < 0.15 and brightness_stability > 0.9:
            recommended_mode = LoopMode.CROSSFADE
        elif norm_motion > 0.45:
            recommended_mode = LoopMode.HYBRID
        else:
            recommended_mode = LoopMode.CROSSFADE

        return VideoAnalysisResult(
            duration=duration,
            fps=round(fps, 3),
            total_frames=total_frames,
            width=width,
            height=height,
            codec=codec,
            bitrate_kbps=round(bitrate_kbps, 1),
            avg_brightness=round(avg_brightness, 2),
            brightness_stability=round(brightness_stability, 3),
            contrast=round(avg_contrast, 2),
            motion_intensity=round(norm_motion, 3),
            scene_changes_detected=scene_changes,
            has_audio=has_audio,
            recommended_mode=recommended_mode,
            suitability_score=round(suitability, 1)
        )
