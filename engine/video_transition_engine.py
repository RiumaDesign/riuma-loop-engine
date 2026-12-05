"""
Video Transition Engine: Adaptive Crossfade, Ping-Pong, Hybrid, and Color/Brightness Matching
"""
import cv2
import numpy as np
from typing import List, Tuple, Optional
from engine.config import LoopMode

class VideoTransitionEngine:
    @staticmethod
    def match_brightness_and_color(
        source_frame: np.ndarray, 
        target_reference: np.ndarray, 
        blend_strength: float = 0.8
    ) -> np.ndarray:
        """
        Adjusts source_frame color distribution and luminance to subtly match target_reference
        using mean/std transfer in LAB color space.
        """
        if blend_strength <= 0.0:
            return source_frame
            
        src_lab = cv2.cvtColor(source_frame, cv2.COLOR_BGR2LAB).astype(np.float32)
        tgt_lab = cv2.cvtColor(target_reference, cv2.COLOR_BGR2LAB).astype(np.float32)
        
        # Calculate mean and std for each channel (L, A, B)
        src_mean = np.mean(src_lab, axis=(0, 1))
        src_std = np.std(src_lab, axis=(0, 1)) + 1e-5
        
        tgt_mean = np.mean(tgt_lab, axis=(0, 1))
        tgt_std = np.std(tgt_lab, axis=(0, 1)) + 1e-5
        
        # Color transfer
        matched_lab = (src_lab - src_mean) * (tgt_std / src_std) + tgt_mean
        matched_lab = np.clip(matched_lab, 0, 255)
        
        # Interpolate between original and matched according to blend_strength
        final_lab = src_lab * (1.0 - blend_strength) + matched_lab * blend_strength
        final_bgr = cv2.cvtColor(final_lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
        return final_bgr

    @staticmethod
    def blend_frames_smooth(
        frame_out: np.ndarray, 
        frame_in: np.ndarray, 
        progress: float
    ) -> np.ndarray:
        """
        Blends two frames using cosine easing:
        weight = 0.5 - 0.5 * cos(pi * progress)
        This avoids the flat/dim mid-fade of naive linear blending.
        """
        p = float(np.clip(progress, 0.0, 1.0))
        # Smooth S-curve easing
        weight_in = 0.5 - 0.5 * np.cos(np.pi * p)
        weight_out = 1.0 - weight_in
        
        blended = cv2.addWeighted(frame_out, weight_out, frame_in, weight_in, 0.0)
        return blended

    @classmethod
    def create_seamless_crossfade_tile(
        cls,
        frames: List[np.ndarray],
        crossfade_frame_count: int,
        match_colors: bool = True
    ) -> List[np.ndarray]:
        """
        Takes raw frames [0 .. N] and produces a seamless loop tile:
        The tail [N - crossfade .. N] is blended with head [0 .. crossfade].
        Output length = len(frames) - crossfade_frame_count.
        Repeating this tile yields seamless, perfectly continuous video playback!
        """
        total = len(frames)
        if crossfade_frame_count >= total // 2:
            crossfade_frame_count = total // 4
            
        if crossfade_frame_count <= 0:
            return frames
            
        head = frames[:crossfade_frame_count]
        tail = frames[-crossfade_frame_count:]
        body = frames[crossfade_frame_count:-crossfade_frame_count]
        
        # Transition zone
        transition_frames: List[np.ndarray] = []
        target_ref = head[0] # Match toward start frame
        
        for i in range(crossfade_frame_count):
            p = i / max(1, crossfade_frame_count - 1)
            t_frame = tail[i]
            h_frame = head[i]
            
            if match_colors:
                # Progressive color matching strength as progress approaches 1.0
                t_frame = cls.match_brightness_and_color(t_frame, target_ref, blend_strength=p * 0.75)
                
            blended = cls.blend_frames_smooth(t_frame, h_frame, p)
            transition_frames.append(blended)
            
        # Seamless tile = [transition_frames + body]
        tile = transition_frames + body
        return tile

    @staticmethod
    def create_ping_pong_tile(frames: List[np.ndarray]) -> List[np.ndarray]:
        """
        Forward -> Reverse tile. Avoids duplicating end frames to prevent pause/freeze.
        """
        if len(frames) <= 2:
            return frames
            
        forward = frames
        # Reverse excluding endpoints to maintain continuous velocity
        reverse = frames[-2:0:-1]
        return forward + reverse
