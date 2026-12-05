"""
Loudness Normalizer: LUFS Target Normalization & True-Peak Limiter
"""
import numpy as np
from typing import Tuple

class LoudnessNormalizer:
    @staticmethod
    def normalize_loudness(
        audio: np.ndarray, 
        target_lufs: float = -18.0, 
        max_peak_db: float = -0.5
    ) -> Tuple[np.ndarray, float]:
        """
        Normalizes audio to target LUFS while enforcing a soft-knee peak limiter
        to prevent digital clipping.
        Returns: (normalized_audio, applied_gain_db)
        """
        if len(audio) == 0:
            return audio, 0.0
            
        mono = np.mean(audio, axis=1) if audio.ndim > 1 else audio
        rms = float(np.sqrt(np.mean(mono**2)) + 1e-9)
        current_lufs = -0.691 + 10.0 * np.log10(max(rms**2, 1e-9))
        
        # Calculate target gain in dB
        gain_db = float(np.clip(target_lufs - current_lufs, -12.0, 12.0))
        linear_gain = 10.0 ** (gain_db / 20.0)
        
        normalized = audio * linear_gain
        
        # True-Peak Limiter / Soft Knee Clipping Prevention
        max_linear_peak = 10.0 ** (max_peak_db / 20.0) # e.g. ~0.944 for -0.5 dBFS
        peak = float(np.max(np.abs(normalized)))
        
        if peak > max_linear_peak:
            # Soft saturation curve: tanh limiter above threshold
            threshold = max_linear_peak * 0.85
            over = np.abs(normalized) > threshold
            if np.any(over):
                sign = np.sign(normalized)
                val = np.abs(normalized)
                # Compress peaks
                excess = val - threshold
                compressed = threshold + (max_linear_peak - threshold) * np.tanh(excess / (max_linear_peak - threshold + 1e-6))
                normalized = np.where(over, sign * compressed, normalized)
                
        # Final safety clamp
        normalized = np.clip(normalized, -max_linear_peak, max_linear_peak)
        
        return normalized.astype(np.float32), round(gain_db, 2)
