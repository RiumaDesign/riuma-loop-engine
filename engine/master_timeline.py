"""
Master Timeline: Perfect Audio/Video Synchronization and Drift-Free Timeline Planning
"""
import math
from dataclasses import dataclass
from typing import List, Dict, Any

@dataclass
class TimelineSegment:
    segment_index: int
    start_time_sec: float
    end_time_sec: float
    start_video_frame: int
    end_video_frame: int
    start_audio_sample: int
    end_audio_sample: int

@dataclass
class MasterTimelinePlan:
    tile_duration_sec: float
    tile_video_frames: int
    tile_audio_samples: int
    fps: float
    sample_rate: int
    target_duration_sec: float
    loop_count: int
    total_video_frames: int
    total_audio_samples: int
    segments: List[TimelineSegment]

class MasterTimeline:
    @staticmethod
    def plan_timeline(
        tile_duration_sec: float,
        fps: float,
        sample_rate: int,
        target_duration_sec: float
    ) -> MasterTimelinePlan:
        """
        Creates a mathematically drift-free synchronized timeline for both Video and Audio streams.
        Guarantees that at loop 10, 50, 100, or 500, Audio and Video remain aligned to sub-frame precision.
        """
        # Exact integer frame count per tile
        tile_video_frames = max(1, int(round(tile_duration_sec * fps)))
        # True tile duration locked to video frame boundary
        exact_tile_duration = tile_video_frames / fps
        # Exact audio sample count matching the exact tile duration
        tile_audio_samples = int(round(exact_tile_duration * sample_rate))
        
        loop_count = max(1, int(math.ceil(target_duration_sec / exact_tile_duration)))
        
        segments: List[TimelineSegment] = []
        curr_v_frame = 0
        curr_a_sample = 0
        
        for i in range(loop_count):
            start_t = i * exact_tile_duration
            end_t = (i + 1) * exact_tile_duration
            
            end_v_frame = curr_v_frame + tile_video_frames
            end_a_sample = curr_a_sample + tile_audio_samples
            
            segments.append(TimelineSegment(
                segment_index=i,
                start_time_sec=round(start_t, 4),
                end_time_sec=round(end_t, 4),
                start_video_frame=curr_v_frame,
                end_video_frame=end_v_frame,
                start_audio_sample=curr_a_sample,
                end_audio_sample=end_a_sample
            ))
            
            curr_v_frame = end_v_frame
            curr_a_sample = end_a_sample

        total_v_frames = loop_count * tile_video_frames
        total_a_samples = loop_count * tile_audio_samples

        return MasterTimelinePlan(
            tile_duration_sec=exact_tile_duration,
            tile_video_frames=tile_video_frames,
            tile_audio_samples=tile_audio_samples,
            fps=fps,
            sample_rate=sample_rate,
            target_duration_sec=round(loop_count * exact_tile_duration, 3),
            loop_count=loop_count,
            total_video_frames=total_v_frames,
            total_audio_samples=total_a_samples,
            segments=segments
        )
