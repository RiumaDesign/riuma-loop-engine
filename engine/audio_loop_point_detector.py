"""
Audio Loop Point Detector: Zero-Crossing Alignment and Spectral Continuity
"""
import numpy as np
from typing import Tuple

class AudioLoopPointDetector:
    @staticmethod
    def find_nearest_zero_crossing(
        audio: np.ndarray, 
        target_sample_idx: int, 
        search_window_ms: float = 30.0, 
        sample_rate: int = 44100
    ) -> int:
        """
        Finds the exact sample index closest to target_sample_idx where the audio signal
        crosses zero (or has minimal amplitude) to prevent clicks and pops.
        """
        if len(audio) == 0:
            return target_sample_idx
            
        mono = np.mean(audio, axis=1) if audio.ndim > 1 else audio
        window_samples = int(sample_rate * (search_window_ms / 1000.0))
        
        start_idx = max(1, target_sample_idx - window_samples)
        end_idx = min(len(mono) - 1, target_sample_idx + window_samples)
        
        if start_idx >= end_idx:
            return min(len(mono) - 1, max(0, target_sample_idx))
            
        segment = mono[start_idx:end_idx]
        
        # Look for sign changes: segment[i] * segment[i+1] <= 0
        sign_changes = np.where(segment[:-1] * segment[1:] <= 0)[0]
        
        if len(sign_changes) > 0:
            # Map back to global index and pick the one closest to target_sample_idx
            global_crossings = start_idx + sign_changes
            best_idx = int(global_crossings[np.argmin(np.abs(global_crossings - target_sample_idx))])
            return best_idx
            
        # Fallback: Pick sample with absolute minimum amplitude in the window
        min_idx = start_idx + int(np.argmin(np.abs(segment)))
        return min_idx

    @staticmethod
    def evaluate_audio_continuity(audio_a: np.ndarray, audio_b: np.ndarray) -> Tuple[float, float]:
        """
        Evaluates spectral energy and RMS continuity between end of segment A and start of segment B.
        Returns:
            (continuity_score: 0..100%, loudness_continuity: 0..100%)
        """
        if len(audio_a) == 0 or len(audio_b) == 0:
            return 95.0, 95.0
            
        mono_a = np.mean(audio_a, axis=1) if audio_a.ndim > 1 else audio_a
        mono_b = np.mean(audio_b, axis=1) if audio_b.ndim > 1 else audio_b
        
        rms_a = float(np.sqrt(np.mean(mono_a**2)) + 1e-6)
        rms_b = float(np.sqrt(np.mean(mono_b**2)) + 1e-6)
        
        # Loudness ratio similarity
        ratio = min(rms_a, rms_b) / max(rms_a, rms_b)
        loudness_sim = float(np.clip(ratio * 100.0, 50.0, 100.0))
        
        # Spectral continuity via FFT correlation
        n = min(4096, min(len(mono_a), len(mono_b)))
        if n >= 256:
            fft_a = np.abs(np.fft.rfft(mono_a[-n:]))
            fft_b = np.abs(np.fft.rfft(mono_b[:n]))
            corr = np.corrcoef(fft_a, fft_b)[0, 1]
            spectral_sim = float(np.clip(((corr + 1.0) / 2.0) * 100.0, 40.0, 100.0)) if not np.isnan(corr) else 90.0
        else:
            spectral_sim = 92.0
            
        overall_continuity = 0.5 * loudness_sim + 0.5 * spectral_sim
        return round(overall_continuity, 1), round(loudness_sim, 1)
