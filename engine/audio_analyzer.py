"""
Audio Analyzer: Waveform, RMS, Peak, Loudness (LUFS), Transients, and Zero-Crossing Analysis
"""
import subprocess
import numpy as np
from pathlib import Path
from typing import Optional, Tuple
from engine.config import AudioAnalysisResult
from engine.hardware import detect_ffmpeg, detect_ffprobe

class AudioAnalyzer:
    def __init__(self, media_path: str):
        self.media_path = str(Path(media_path).resolve())
        self.ffmpeg_bin = detect_ffmpeg()
        self.ffprobe_bin = detect_ffprobe()

    def detect_native_sample_rate(self) -> int:
        cmd = [
            self.ffprobe_bin, "-v", "quiet",
            "-show_entries", "stream=sample_rate",
            "-select_streams", "a:0",
            "-of", "default=noprint_wrappers=1:nokey=1",
            self.media_path
        ]
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
            sr = int(res.stdout.strip())
            return sr if sr >= 8000 else 48000
        except Exception:
            return 48000

    def extract_pcm_audio(self, sample_rate: Optional[int] = None) -> Optional[Tuple[np.ndarray, int]]:
        """
        Extracts raw 16-bit PCM audio stream using ffmpeg into a NumPy array.
        Returns (samples_array, sample_rate) or None if no audio exists.
        """
        sr = sample_rate or self.detect_native_sample_rate()
        cmd = [
            self.ffmpeg_bin,
            "-v", "quiet",
            "-i", self.media_path,
            "-vn",
            "-ac", "2",        # Stereo
            "-ar", str(sr),    # Native sample rate
            "-f", "s16le",     # 16-bit PCM Little Endian
            "-"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0 or len(res.stdout) == 0:
            return None
            
        # Convert byte buffer to float32 normalized [-1.0, 1.0]
        raw_data = np.frombuffer(res.stdout, dtype=np.int16)
        if len(raw_data) == 0:
            return None
            
        # Reshape to (N, 2)
        samples = raw_data.reshape(-1, 2).astype(np.float32) / 32768.0
        return samples, sr

    def analyze(self) -> AudioAnalysisResult:
        pcm = self.extract_pcm_audio()
        if pcm is None:
            return AudioAnalysisResult(has_audio=False)
            
        samples, sr = pcm
        total_samples = len(samples)
        duration = total_samples / sr
        
        # Mono mixdown for analysis
        mono = np.mean(samples, axis=1)
        
        # RMS & Peak
        rms = float(np.sqrt(np.mean(mono**2)))
        peak = float(np.max(np.abs(mono)))
        peak_db = 20.0 * np.log10(max(peak, 1e-5))
        
        # Approximate LUFS (K-weighting approximation)
        lufs = float(np.clip(-0.691 + 10.0 * np.log10(max(rms**2, 1e-9)), -70.0, 0.0))
        
        # Zero-Crossing Rate
        zero_crossings = np.nonzero(np.diff(mono > 0))[0]
        zcr = float(len(zero_crossings) / max(1, total_samples))
        
        # Transient density (rapid jumps in local energy)
        frame_len = int(sr * 0.02) # 20ms windows
        if len(mono) >= frame_len * 2:
            num_frames = len(mono) // frame_len
            framed = mono[:num_frames * frame_len].reshape(num_frames, frame_len)
            frame_energies = np.sum(framed**2, axis=1)
            diff_energies = np.diff(frame_energies)
            transients = np.sum(diff_energies > (np.mean(frame_energies) * 3.0 + 1e-4))
            transient_density = float(transients / max(1, num_frames))
            
            # Energy stability across windows
            e_std = float(np.std(frame_energies))
            e_mean = float(np.mean(frame_energies))
            stability = max(0.0, min(1.0, 1.0 - (e_std / (e_mean + 1e-4))))
        else:
            transient_density = 0.0
            stability = 1.0

        # Spectral Centroid estimation via FFT
        if len(mono) > 1024:
            fft_data = np.abs(np.fft.rfft(mono[:8192]))
            freqs = np.fft.rfftfreq(len(mono[:8192]), 1.0 / sr)
            spectral_centroid = float(np.sum(freqs * fft_data) / (np.sum(fft_data) + 1e-6))
        else:
            spectral_centroid = 1000.0

        return AudioAnalysisResult(
            has_audio=True,
            duration=round(duration, 3),
            sample_rate=sr,
            channels=2,
            rms_energy=round(rms, 4),
            peak_db=round(peak_db, 2),
            lufs_loudness=round(lufs, 1),
            spectral_centroid=round(spectral_centroid, 1),
            transient_density=round(transient_density, 3),
            zero_crossing_rate=round(zcr, 4),
            background_noise_stability=round(stability, 3)
        )
