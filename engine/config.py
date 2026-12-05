"""
Configuration and Data Models for Seamless Video & Audio Loop Engine
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Dict, Any

class LoopMode(str, Enum):
    AUTO = "auto"
    CROSSFADE = "crossfade"
    PING_PONG = "ping_pong"
    HYBRID = "hybrid"

class QualityRating(str, Enum):
    EXCELLENT = "★★★★★ Excellent"
    VERY_GOOD = "★★★★☆ Very Good"
    GOOD = "★★★☆☆ Good"
    FAIR = "★★☆☆☆ Fair / Needs Adjustment"
    POOR = "★☆☆☆☆ Poor / High Discontinuity"

@dataclass
class VideoAnalysisResult:
    duration: float
    fps: float
    total_frames: int
    width: int
    height: int
    codec: str
    bitrate_kbps: float
    avg_brightness: float
    brightness_stability: float # 0.0 to 1.0
    contrast: float
    motion_intensity: float    # 0.0 (static) to 1.0 (very fast)
    scene_changes_detected: int
    has_audio: bool
    recommended_mode: LoopMode = LoopMode.CROSSFADE
    suitability_score: float = 0.0

@dataclass
class AudioAnalysisResult:
    has_audio: bool
    duration: float = 0.0
    sample_rate: int = 44100
    channels: int = 2
    rms_energy: float = 0.0
    peak_db: float = -99.0
    lufs_loudness: float = -24.0
    spectral_centroid: float = 0.0
    transient_density: float = 0.0
    zero_crossing_rate: float = 0.0
    background_noise_stability: float = 1.0

@dataclass
class LoopCandidate:
    candidate_id: int
    start_time: float
    end_time: float
    start_frame: int
    end_frame: int
    visual_similarity: float      # 0.0 to 100.0%
    motion_continuity: float      # 0.0 to 100.0%
    brightness_continuity: float  # 0.0 to 100.0%
    audio_continuity: float       # 0.0 to 100.0%
    audio_loudness_continuity: float # 0.0 to 100.0%
    overall_score: float          # 0.0 to 100.0%
    recommended_transition_sec: float = 1.5
    loop_mode: LoopMode = LoopMode.CROSSFADE

@dataclass
class LoopQualityReport:
    overall_score: float
    rating: QualityRating
    visual_similarity: float
    motion_continuity: float
    brightness_continuity: float
    audio_continuity: float
    loudness_continuity: float
    details: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

@dataclass
class EngineConfig:
    # Loop Settings
    loop_mode: LoopMode = LoopMode.AUTO
    target_duration_sec: float = 60.0 # Duration of output video
    smart_loop_point: bool = True
    transition_duration: Optional[float] = None # None means auto-calculate
    
    # Visual Adjustments
    motion_compensation: bool = True
    frame_interpolation: bool = False # Off by default to avoid blur artifacts
    brightness_matching: bool = True
    color_matching: bool = True
    
    # Audio Adjustments
    audio_seamless: bool = True
    audio_crossfade_duration: Optional[float] = None
    zero_crossing: bool = True
    micro_fade_ms: float = 20.0
    loudness_normalization: bool = True
    target_lufs: float = -18.0
    ambient_randomization: bool = False
    
    # Hardware & Performance
    use_hardware_accel: bool = True
    preview_mode: bool = False # Fast preview proxy
    preview_resolution: str = "1280x720"
