"""
Synthetic Test Video & Audio Generator
Generates realistic ambient video and audio for acceptance testing:
A. Rain ambience (falling raindrops + rain sound)
B. Fireplace (flickering flame glow + crackling fire audio)
C. Cozy bedroom (soft warm interior + subtle ambient hum)
D. Ocean waves (oscillating wave brightness/motion + wave sound)
E. Moving clouds (slow drifting gradient + gentle breeze)
F. Static room (stable lighting + room tone)
"""
import os
import cv2
import numpy as np
import scipy.io.wavfile as wav
import subprocess
from engine.hardware import detect_ffmpeg

class SyntheticTestGenerator:
    @staticmethod
    def generate_test_case(
        case_name: str, 
        output_path: str, 
        duration_sec: float = 6.0, 
        fps: float = 30.0, 
        width: int = 1280, 
        height: int = 720
    ) -> str:
        """
        Generates synthetic video and audio for testing loop engine.
        """
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        ffmpeg_bin = detect_ffmpeg()
        total_frames = int(round(duration_sec * fps))
        sample_rate = 44100
        total_samples = int(duration_sec * sample_rate)
        
        # Audio synthesis
        t_audio = np.linspace(0, duration_sec, total_samples, endpoint=False, dtype=np.float32)
        rng = np.random.RandomState(1337)
        
        # 1. Synthesize Video Frames
        frames = []
        
        if case_name == "rain":
            # Rain streaks falling downwards
            drops = [{"x": rng.randint(0, width), "y": rng.randint(0, height), "speed": rng.randint(18, 32), "len": rng.randint(15, 30)} for _ in range(250)]
            for f in range(total_frames):
                img = np.zeros((height, width, 3), dtype=np.uint8)
                img[:] = (25, 20, 20) # Dark cloudy backdrop
                for d in drops:
                    d["y"] = (d["y"] + d["speed"]) % height
                    pt1 = (d["x"], d["y"])
                    pt2 = (d["x"] - 2, min(height - 1, d["y"] + d["len"]))
                    cv2.line(img, pt1, pt2, (180, 195, 215), 1, cv2.LINE_AA)
                frames.append(img)
            # Audio: Pink-noise-like rain sound
            white_noise = rng.normal(0, 0.15, total_samples).astype(np.float32)
            # Low pass filter approximation via cumsum
            rain_audio = np.convolve(white_noise, np.ones(15)/15, mode='same')
            audio_data = np.column_stack([rain_audio, rain_audio * 0.95])

        elif case_name == "fireplace":
            # Fireplace flickering glow
            for f in range(total_frames):
                flicker = 0.8 + 0.2 * np.sin(f * 0.4) + 0.1 * rng.uniform(-1, 1)
                img = np.zeros((height, width, 3), dtype=np.uint8)
                center = (width // 2, int(height * 0.7))
                radius = int(220 * flicker)
                cv2.circle(img, center, radius, (20, int(80 * flicker), int(220 * flicker)), -1)
                img = cv2.GaussianBlur(img, (99, 99), 0)
                frames.append(img)
            # Audio: Low rumble + occasional crackle pops
            rumble = 0.08 * np.sin(2 * np.pi * 65 * t_audio)
            crackle = np.zeros(total_samples, dtype=np.float32)
            pop_indices = rng.choice(total_samples, size=int(duration_sec * 6), replace=False)
            crackle[pop_indices] = rng.uniform(0.3, 0.7, size=len(pop_indices))
            fire_audio = rumble + crackle
            audio_data = np.column_stack([fire_audio, fire_audio])

        elif case_name == "ocean":
            # Ocean waves oscillating
            for f in range(total_frames):
                wave_y = int(height * 0.5 + 40 * np.sin(2 * np.pi * f / (fps * 3.0)))
                img = np.zeros((height, width, 3), dtype=np.uint8)
                img[:wave_y] = (140, 100, 40) # Sky/horizon
                img[wave_y:] = (110, 60, 20)  # Water
                cv2.line(img, (0, wave_y), (width, wave_y), (220, 220, 220), 4)
                frames.append(img)
            # Audio: Modulated wave roar
            mod = 0.5 + 0.5 * np.sin(2 * np.pi * t_audio / 3.0)
            noise = rng.normal(0, 0.12, total_samples).astype(np.float32)
            ocean_audio = noise * mod
            audio_data = np.column_stack([ocean_audio, ocean_audio])

        elif case_name == "bedroom":
            # Cozy bedroom warm static lamp lighting with very subtle curtain motion
            for f in range(total_frames):
                img = np.zeros((height, width, 3), dtype=np.uint8)
                img[:] = (35, 45, 60) # Warm ambient tone
                # Soft lamp light
                cv2.circle(img, (int(width * 0.8), int(height * 0.3)), 180, (60, 110, 160), -1)
                # Subtle plant/curtain swaying
                curtain_x = int(120 + 6 * np.sin(2 * np.pi * f / (fps * 4.0)))
                cv2.rectangle(img, (curtain_x, 0), (curtain_x + 80, height), (30, 35, 45), -1)
                img = cv2.GaussianBlur(img, (45, 45), 0)
                frames.append(img)
            # Audio: Gentle room tone + distant warm hum
            room_tone = 0.04 * np.sin(2 * np.pi * 50 * t_audio) + rng.normal(0, 0.01, total_samples)
            audio_data = np.column_stack([room_tone, room_tone])

        else: # static / clouds
            # Clouds slow drift
            for f in range(total_frames):
                offset = int((f * 2) % width)
                img = np.zeros((height, width, 3), dtype=np.uint8)
                img[:] = (180, 140, 90) # Blue sky
                cv2.circle(img, ((width // 2 + offset) % width, height // 3), 100, (230, 230, 230), -1)
                img = cv2.GaussianBlur(img, (55, 55), 0)
                frames.append(img)
            breeze = 0.05 * np.sin(2 * np.pi * 120 * t_audio) + rng.normal(0, 0.02, total_samples)
            audio_data = np.column_stack([breeze, breeze])

        # Write temp video and audio
        temp_v = output_path.replace(".mp4", "_raw.mp4")
        temp_a = output_path.replace(".mp4", "_raw.wav")
        
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        vw = cv2.VideoWriter(temp_v, fourcc, fps, (width, height))
        for frame in frames:
            vw.write(frame)
        vw.release()

        int_pcm = (np.clip(audio_data, -1.0, 1.0) * 32767.0).astype(np.int16)
        wav.write(temp_a, sample_rate, int_pcm)

        # Mux with FFmpeg
        mux_cmd = [
            ffmpeg_bin, "-y",
            "-i", temp_v,
            "-i", temp_a,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "20",
            "-c:a", "aac",
            "-b:a", "192k",
            output_path
        ]
        subprocess.run(mux_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

        if os.path.exists(temp_v):
            os.remove(temp_v)
        if os.path.exists(temp_a):
            os.remove(temp_a)

        return output_path
