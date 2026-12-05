"""
Audio Crossfade Engine: S-Curve Equal-Power Crossfade, Gapless Stream Generation, and Ambient Randomization
"""
import numpy as np
from typing import Optional

class AudioCrossfadeEngine:
    @staticmethod
    def equal_power_crossfade(
        audio_out: np.ndarray, 
        audio_in: np.ndarray, 
        fade_samples: int
    ) -> np.ndarray:
        """
        Crossfades two overlapping audio buffers using smoothed S-curve equal-power weights.
        w_out^2 + w_in^2 = 1.0 (maintains constant acoustic energy without dips).
        Smooth derivative (zero jerk) at both ends avoids clicks.
        """
        fade_samples = min(fade_samples, len(audio_out), len(audio_in))
        if fade_samples <= 0:
            return np.zeros((0, audio_out.shape[1] if audio_out.ndim > 1 else 1), dtype=np.float32)
            
        t = np.linspace(0.0, 1.0, fade_samples, endpoint=False, dtype=np.float32)
        # S-curve smoothed progress
        t_smooth = 0.5 - 0.5 * np.cos(np.pi * t)
        
        # Equal-power curves
        w_out = np.cos(0.5 * np.pi * t_smooth)
        w_in = np.sin(0.5 * np.pi * t_smooth)
        
        seg_out = audio_out[-fade_samples:]
        seg_in = audio_in[:fade_samples]
        
        if seg_out.ndim == 2:
            w_out = w_out[:, np.newaxis]
            w_in = w_in[:, np.newaxis]
            
        blended = (seg_out * w_out) + (seg_in * w_in)
        return blended

    @classmethod
    def create_seamless_audio_tile(
        cls,
        raw_audio: np.ndarray,
        crossfade_samples: int,
        target_exact_samples: Optional[int] = None,
        sample_rate: int = 48000
    ) -> np.ndarray:
        """
        Creates a mathematically continuous, gapless audio tile of exact duration.
        The tail of the segment is equal-power crossfaded into the head, so when
        repeated, tile[end] flows seamlessly into tile[start] with zero volume dip.
        """
        total_len = len(raw_audio)
        if total_len < 100:
            return raw_audio

        # Cap crossfade to 45% of total audio length
        crossfade_samples = max(64, min(crossfade_samples, int(total_len * 0.45)))
        
        target_len = target_exact_samples if target_exact_samples is not None else (total_len - crossfade_samples)
        
        # Ensure we don't exceed raw_audio bounds
        if target_len + crossfade_samples <= total_len:
            seg = raw_audio[:target_len + crossfade_samples]
        else:
            seg = raw_audio

        k = crossfade_samples
        head = seg[:k]
        body = seg[k:target_len]
        tail = seg[target_len:target_len + k]
        
        if len(tail) < k:
            # Fallback to absolute tail if target exceeds segment
            tail = seg[-k:]
            
        # S-curve equal-power crossfade
        t = np.linspace(0.0, 1.0, k, endpoint=False, dtype=np.float32)
        t_smooth = 0.5 - 0.5 * np.cos(np.pi * t)
        w_out = np.cos(0.5 * np.pi * t_smooth)
        w_in = np.sin(0.5 * np.pi * t_smooth)
        
        if seg.ndim == 2:
            w_out = w_out[:, np.newaxis]
            w_in = w_in[:, np.newaxis]
            
        transition_zone = (tail * w_out) + (head * w_in)
        
        # Tile layout: [body, transition_zone]
        # In this order:
        # 1. body ends at index target_len - 1
        # 2. transition_zone starts with tail[0] = seg[target_len] -> 100% continuous with body
        # 3. transition_zone ends with head[-1] = seg[k-1]
        # 4. next repeat begins with body[0] = seg[k] -> 100% continuous with next repeat!
        tile = np.concatenate([body, transition_zone], axis=0)
        
        # Guarantee exact sample count match
        if target_exact_samples is not None:
            if len(tile) > target_exact_samples:
                tile = tile[:target_exact_samples]
            elif len(tile) < target_exact_samples:
                diff = target_exact_samples - len(tile)
                pad = np.repeat(tile[-1:], diff, axis=0)
                tile = np.concatenate([tile, pad], axis=0)
                
        return tile

    @staticmethod
    def generate_full_continuous_audio(
        tile_audio: np.ndarray,
        loop_count: int,
        target_total_samples: int,
        randomize: bool = False,
        sample_rate: int = 48000
    ) -> np.ndarray:
        """
        Generates the entire uninterrupted audio stream in pure uncompressed PCM
        for all loops to prevent container-level AAC priming glitches.
        """
        tile_len = len(tile_audio)
        channels = tile_audio.shape[1] if tile_audio.ndim > 1 else 1
        
        full_stream = np.zeros((target_total_samples, channels), dtype=np.float32)
        
        for i in range(loop_count):
            start = i * tile_len
            end = min(target_total_samples, start + tile_len)
            chunk_len = end - start
            if chunk_len <= 0:
                break
                
            curr_tile = tile_audio[:chunk_len].copy()
            if randomize and i > 0:
                curr_tile = AudioCrossfadeEngine.apply_ambient_randomization(curr_tile, i, sample_rate)
                
            full_stream[start:end] = curr_tile
            
        return full_stream

    @staticmethod
    def apply_ambient_randomization(
        audio: np.ndarray, 
        loop_iteration: int,
        sample_rate: int = 48000
    ) -> np.ndarray:
        """
        Adds subtle (0.5% - 1.5%) natural variations across loop iterations
        so repetitive ambient sounds remain organic.
        """
        if loop_iteration == 0:
            return audio
            
        result = audio.copy()
        rng = np.random.RandomState(loop_iteration * 97)
        
        # Subtle organic gain drift (+/- 1%)
        gain = 1.0 + float(rng.uniform(-0.01, 0.01))
        result *= gain
        
        # Subtle stereo flutter (+/- 0.5%)
        if result.ndim == 2 and result.shape[1] == 2:
            pan = float(rng.uniform(-0.005, 0.005))
            result[:, 0] *= (1.0 + pan)
            result[:, 1] *= (1.0 - pan)
            
        return result
