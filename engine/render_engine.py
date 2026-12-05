"""
Render Engine: Memory-Optimized Rendering, Fast Preview, and Hardware Accelerated Final Export
"""
import os
import sys
import tempfile
import subprocess
import cv2
import numpy as np
from pathlib import Path
from typing import Callable, Optional, Dict, Any, List

from engine.config import EngineConfig, LoopCandidate, LoopMode
from engine.hardware import detect_ffmpeg, get_optimal_encoders
from engine.video_analyzer import VideoAnalyzer
from engine.loop_point_detector import LoopPointDetector
from engine.audio_analyzer import AudioAnalyzer
from engine.audio_loop_point_detector import AudioLoopPointDetector
from engine.audio_crossfade_engine import AudioCrossfadeEngine
from engine.loudness_normalizer import LoudnessNormalizer
from engine.video_transition_engine import VideoTransitionEngine
from engine.master_timeline import MasterTimeline, MasterTimelinePlan
from engine.quality_analyzer import QualityAnalyzer

ProgressCallback = Callable[[float, str], None]

class RenderEngine:
    def __init__(self, config: Optional[EngineConfig] = None):
        self.config = config or EngineConfig()
        self.ffmpeg_bin = detect_ffmpeg()
        self.encoder_info = get_optimal_encoders() if self.config.use_hardware_accel else {
            "type": "CPU (libx264)",
            "video_codec": "libx264",
            "preview_preset": "ultrafast",
            "render_preset": "medium",
            "extra_args": ["-crf", "18"],
            "audio_codec": "aac",
            "has_hw": False
        }

    def render_loop(
        self,
        input_video_path: str,
        output_video_path: str,
        candidate: Optional[LoopCandidate] = None,
        on_progress: Optional[ProgressCallback] = None
    ) -> Dict[str, Any]:
        """
        Executes complete seamless loop pipeline:
        1. Media Analysis & Verification
        2. Candidate Loop Selection
        3. Master Tile Generation (Seamless Video Tile + Seamless Audio Tile)
        4. Streamed Master Timeline Export (Memory-Optimized)
        """
        def update_progress(pct: float, msg: str):
            if on_progress:
                on_progress(pct, msg)

        update_progress(5.0, "Menganalisis karakteristik video...")
        v_analyzer = VideoAnalyzer(input_video_path)
        v_info = v_analyzer.analyze()

        update_progress(15.0, "Menganalisis audio waveform & zero-crossings...")
        a_analyzer = AudioAnalyzer(input_video_path)
        a_info = a_analyzer.analyze()

        # Determine Candidate
        if candidate is None:
            update_progress(25.0, "Mencari titik loop terbaik (Smart Loop Point)...")
            detector = LoopPointDetector(
                input_video_path, v_info.fps, v_info.duration, v_info.total_frames
            )
            candidates = detector.find_candidates(top_k=3, motion_intensity=v_info.motion_intensity)
            candidate = candidates[0]

        # Determine loop mode
        mode = self.config.loop_mode
        if mode == LoopMode.AUTO or str(mode) == "auto":
            raw_mode = candidate.loop_mode or v_info.recommended_mode
            mode = LoopMode(raw_mode.value if hasattr(raw_mode, "value") else str(raw_mode))
        elif isinstance(mode, str):
            mode = LoopMode(mode)

        mode_name = mode.value if hasattr(mode, "value") else str(mode)

        # Determine transition duration
        xfade_sec = self.config.transition_duration or candidate.recommended_transition_sec
        # Cap crossfade to 45% of segment duration
        seg_dur = candidate.end_time - candidate.start_time
        xfade_sec = min(xfade_sec, seg_dur * 0.45)
        xfade_frames = max(2, int(round(xfade_sec * v_info.fps)))

        update_progress(35.0, f"Mengekstrak frame video untuk titik loop ({candidate.start_time:.2f}s -> {candidate.end_time:.2f}s)...")
        cap = cv2.VideoCapture(input_video_path)
        cap.set(cv2.CAP_PROP_POS_FRAMES, candidate.start_frame)
        
        frames: List[np.ndarray] = []
        frame_span = candidate.end_frame - candidate.start_frame
        
        # In preview mode, resize frames for ultra-fast processing
        target_w, target_h = v_info.width, v_info.height
        if self.config.preview_mode:
            scale = min(1.0, 720.0 / max(target_w, target_h))
            target_w = int(target_w * scale)
            target_h = int(target_h * scale)
            # Ensure even dimensions for H.264
            target_w = target_w if target_w % 2 == 0 else target_w - 1
            target_h = target_h if target_h % 2 == 0 else target_h - 1

        for _ in range(frame_span):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            if self.config.preview_mode and scale < 1.0:
                frame = cv2.resize(frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
            frames.append(frame)
        cap.release()

        if len(frames) < xfade_frames * 2:
            raise ValueError(f"Video segment too short ({len(frames)} frames) for {xfade_frames} crossfade frames.")

        update_progress(50.0, f"Membangun seamless video tile (Mode: {mode_name.upper()})...")
        if mode == LoopMode.PING_PONG:
            video_tile_frames = VideoTransitionEngine.create_ping_pong_tile(frames)
        else: # CROSSFADE or HYBRID
            video_tile_frames = VideoTransitionEngine.create_seamless_crossfade_tile(
                frames, 
                crossfade_frame_count=xfade_frames,
                match_colors=self.config.color_matching
            )

        tile_frame_count = len(video_tile_frames)
        tile_dur_sec = tile_frame_count / v_info.fps

        # Process Audio
        audio_tile_samples = None
        sr = 48000
        full_audio_path = None
        temp_dir = tempfile.mkdtemp(prefix="riuma_loop_")
        tile_video_path = os.path.join(temp_dir, "tile_video.mp4")

        # Encode video tile
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out_writer = cv2.VideoWriter(tile_video_path, fourcc, v_info.fps, (target_w, target_h))
        for f in video_tile_frames:
            out_writer.write(f)
        out_writer.release()

        if a_info.has_audio and self.config.audio_seamless:
            update_progress(60.0, "Memproses equal-power audio crossfade & zero-crossing...")
            native_sr = a_analyzer.detect_native_sample_rate()
            pcm_data = a_analyzer.extract_pcm_audio(sample_rate=native_sr)
            if pcm_data is not None:
                raw_samples, sr = pcm_data
                start_sample = int(candidate.start_time * sr)
                end_sample = min(len(raw_samples), int(candidate.end_time * sr))
                
                # Zero-crossing optimization at cut boundaries
                if self.config.zero_crossing:
                    start_sample = AudioLoopPointDetector.find_nearest_zero_crossing(raw_samples, start_sample, sample_rate=sr)
                    end_sample = AudioLoopPointDetector.find_nearest_zero_crossing(raw_samples, end_sample, sample_rate=sr)
                    
                seg_audio = raw_samples[start_sample:end_sample]
                
                # Audio crossfade duration (configurable, default at least 1.5s for ambient sound)
                audio_xfade_sec = self.config.audio_crossfade_duration or max(1.5, xfade_sec)
                a_xfade_samples = int(audio_xfade_sec * sr)
                target_a_samples = int(round(tile_dur_sec * sr))
                
                # Create seamless, gapless audio tile
                audio_tile_samples = AudioCrossfadeEngine.create_seamless_audio_tile(
                    seg_audio, 
                    crossfade_samples=a_xfade_samples,
                    target_exact_samples=target_a_samples,
                    sample_rate=sr
                )

                # Gentle loudness normalization if enabled
                if self.config.loudness_normalization:
                    audio_tile_samples, _ = LoudnessNormalizer.normalize_loudness(
                        audio_tile_samples, target_lufs=self.config.target_lufs
                    )

        update_progress(70.0, "Menyusun Master Timeline & sinkronisasi A/V...")
        timeline = MasterTimeline.plan_timeline(
            tile_duration_sec=tile_dur_sec,
            fps=v_info.fps,
            sample_rate=sr,
            target_duration_sec=self.config.target_duration_sec
        )

        # Generate full continuous audio stream to avoid MP4 container AAC priming glitches
        if audio_tile_samples is not None:
            update_progress(75.0, f"Menghasilkan audio kontinu tanpa celah ({timeline.loop_count} loops)...")
            full_audio = AudioCrossfadeEngine.generate_full_continuous_audio(
                audio_tile_samples,
                loop_count=timeline.loop_count,
                target_total_samples=timeline.total_audio_samples,
                randomize=self.config.ambient_randomization,
                sample_rate=sr
            )
            import scipy.io.wavfile as wav
            full_audio_path = os.path.join(temp_dir, "full_continuous_audio.wav")
            int_pcm = (np.clip(full_audio, -1.0, 1.0) * 32767.0).astype(np.int16)
            wav.write(full_audio_path, sr, int_pcm)

        update_progress(85.0, f"Merender output final ({timeline.loop_count} loops, {timeline.target_duration_sec:.1f}s, Akselerasi: {self.encoder_info['type']})...")
        
        preset = self.encoder_info["preview_preset"] if self.config.preview_mode else self.encoder_info["render_preset"]
        v_codec = self.encoder_info["video_codec"]
        
        export_cmd = [
            self.ffmpeg_bin, "-y",
            "-stream_loop", str(timeline.loop_count - 1),
            "-i", tile_video_path,
        ]
        
        if full_audio_path is not None:
            export_cmd.extend(["-i", full_audio_path])
            
        export_cmd.extend([
            "-t", str(timeline.target_duration_sec),
            "-c:v", v_codec,
            "-preset", preset
        ])
        export_cmd.extend(self.encoder_info.get("extra_args", []))
        
        if full_audio_path is not None:
            export_cmd.extend(["-c:a", "aac", "-b:a", "256k", "-shortest"])
            
        export_cmd.extend([
            "-movflags", "+faststart",
            output_video_path
        ])

        res = subprocess.run(export_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res.returncode != 0:
            # Fallback to libx264 if hardware encoder errored
            print(f"[RenderEngine] HW encoder failed, falling back to CPU: {res.stderr}")
            cpu_cmd = [
                self.ffmpeg_bin, "-y",
                "-stream_loop", str(timeline.loop_count - 1),
                "-i", tile_video_path,
            ]
            if full_audio_path is not None:
                cpu_cmd.extend(["-i", full_audio_path])
            cpu_cmd.extend([
                "-t", str(timeline.target_duration_sec),
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
            ])
            if full_audio_path is not None:
                cpu_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
            cpu_cmd.extend(["-movflags", "+faststart", output_video_path])
            subprocess.run(cpu_cmd, check=True)

        # Cleanup temp directory
        try:
            for p in [tile_video_path, full_audio_path]:
                if p and os.path.exists(p):
                    os.remove(p)
            os.rmdir(temp_dir)
        except Exception:
            pass

        update_progress(100.0, "Selesai! Seamless loop berhasil dihasilkan.")

        quality_report = QualityAnalyzer.evaluate(candidate, has_audio=a_info.has_audio)

        return {
            "status": "success",
            "output_path": output_video_path,
            "target_duration_sec": timeline.target_duration_sec,
            "loop_count": timeline.loop_count,
            "tile_duration_sec": round(tile_dur_sec, 3),
            "encoder_used": self.encoder_info["type"],
            "quality_report": quality_report,
            "candidate_used": candidate
        }

    def generate_preview_comparison(
        self,
        input_video_path: str,
        output_seamless_preview: str,
        output_raw_preview: str,
        candidate: Optional[LoopCandidate] = None,
        on_progress: Optional[ProgressCallback] = None
    ) -> Dict[str, Any]:
        """
        Generates fast preview (Seamless vs Raw cut) for A/B comparison.
        Previews exactly 2 loops to inspect the transition boundary.
        """
        orig_preview_mode = self.config.preview_mode
        orig_dur = self.config.target_duration_sec
        try:
            self.config.preview_mode = True
            
            # 1. Seamless Preview (2 loops)
            v_analyzer = VideoAnalyzer(input_video_path)
            v_info = v_analyzer.analyze()
            
            if candidate is None:
                detector = LoopPointDetector(input_video_path, v_info.fps, v_info.duration, v_info.total_frames)
                candidates = detector.find_candidates(top_k=1)
                candidate = candidates[0]
                
            seg_len = candidate.end_time - candidate.start_time
            self.config.target_duration_sec = seg_len * 2.0
            
            seamless_res = self.render_loop(
                input_video_path=input_video_path,
                output_video_path=output_seamless_preview,
                candidate=candidate,
                on_progress=lambda p, m: on_progress(p * 0.5, f"[Seamless] {m}") if on_progress else None
            )

            # 2. Raw Hard Cut Preview for A/B comparison (simply repeating without crossfade)
            if on_progress:
                on_progress(60.0, "[Original A/B] Menghasilkan raw cut comparison...")
                
            cmd_raw = [
                self.ffmpeg_bin, "-y",
                "-ss", str(candidate.start_time),
                "-to", str(candidate.end_time),
                "-i", input_video_path,
                "-c:v", "copy",
                output_raw_preview.replace(".mp4", "_seg.mp4")
            ]
            subprocess.run(cmd_raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            
            seg_tmp = output_raw_preview.replace(".mp4", "_seg.mp4")
            cmd_repeat = [
                self.ffmpeg_bin, "-y",
                "-stream_loop", "1",
                "-i", seg_tmp,
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-c:a", "aac",
                output_raw_preview
            ]
            subprocess.run(cmd_repeat, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if os.path.exists(seg_tmp):
                os.remove(seg_tmp)
                
            if on_progress:
                on_progress(100.0, "Preview comparison siap!")
                
            return {
                "seamless_preview": output_seamless_preview,
                "raw_preview": output_raw_preview,
                "candidate": candidate,
                "quality_report": seamless_res["quality_report"]
            }
        finally:
            self.config.preview_mode = orig_preview_mode
            self.config.target_duration_sec = orig_dur
