"""
Hardware Acceleration Detector for FFmpeg (NVENC, QSV, AMF, CPU Fallback)
"""
import os
import subprocess
import shutil
from pathlib import Path
from typing import Dict, List


def _find_binary(binary_name: str, env_var: str, extra_candidates: List[str]) -> str:
    """Resolve an executable from env var, PATH, or optional fallback locations."""
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        env_path = Path(env_val)
        if env_path.is_dir():
            for name in (f"{binary_name}.exe", binary_name):
                candidate = env_path / name
                if candidate.is_file():
                    return str(candidate)
        resolved = shutil.which(env_val)
        if resolved:
            return resolved
        if env_path.is_file():
            return str(env_path)

    on_path = shutil.which(binary_name)
    if on_path:
        return on_path

    # If FFMPEG_PATH is set and we're looking for ffprobe, check alongside ffmpeg.
    if binary_name == "ffprobe":
        ffmpeg_env = os.environ.get("FFMPEG_PATH", "").strip()
        if ffmpeg_env:
            ffmpeg_parent = Path(ffmpeg_env) if Path(ffmpeg_env).is_dir() else Path(ffmpeg_env).parent
            for name in ("ffprobe.exe", "ffprobe"):
                sibling = ffmpeg_parent / name
                if sibling.is_file():
                    return str(sibling)

    for candidate in extra_candidates:
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
        if Path(candidate).is_file():
            return candidate

    return binary_name


def detect_ffmpeg() -> str:
    """Find ffmpeg binary path via FFMPEG_PATH, PATH, or standard install folders."""
    return _find_binary(
        "ffmpeg",
        "FFMPEG_PATH",
        [r"C:\ffmpeg\bin\ffmpeg.exe", r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"],
    )


def detect_ffprobe() -> str:
    """Find ffprobe binary path via FFPROBE_PATH, FFMPEG_PATH sibling, PATH, or standard folders."""
    return _find_binary(
        "ffprobe",
        "FFPROBE_PATH",
        [r"C:\ffmpeg\bin\ffprobe.exe", r"C:\Program Files\ffmpeg\bin\ffprobe.exe"],
    )

def test_nvenc_support(ffmpeg_bin: str) -> bool:
    """Check if h264_nvenc is usable with current GPU drivers."""
    try:
        cmd = [
            ffmpeg_bin, "-y", "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
            "-c:v", "h264_nvenc", "-f", "null", "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
        return res.returncode == 0
    except Exception:
        return False

def get_optimal_encoders() -> Dict[str, str]:
    """
    Returns optimal video and audio encoder settings based on system capabilities.
    """
    ffmpeg_bin = detect_ffmpeg()
    has_nvenc = test_nvenc_support(ffmpeg_bin)
    
    if has_nvenc:
        return {
            "type": "NVIDIA NVENC",
            "video_codec": "h264_nvenc",
            "preview_preset": "p1", # ultra fast
            "render_preset": "p5",  # high quality
            "extra_args": ["-cq", "20", "-b:v", "0"],
            "audio_codec": "aac",
            "has_hw": True
        }
    else:
        return {
            "type": "CPU (libx264)",
            "video_codec": "libx264",
            "preview_preset": "ultrafast",
            "render_preset": "medium",
            "extra_args": ["-crf", "18"],
            "audio_codec": "aac",
            "has_hw": False
        }
