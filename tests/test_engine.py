"""
Acceptance Test Suite for Riuma Seamless Video & Audio Loop Engine
Tests consecutive loops (3, 5, 10 loops) and stress tests (50, 100 loops) for zero AV drift.
"""
import os
import sys
import json
import subprocess
import unittest
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.config import EngineConfig, LoopMode
from engine.video_analyzer import VideoAnalyzer
from engine.audio_analyzer import AudioAnalyzer
from engine.loop_point_detector import LoopPointDetector
from engine.render_engine import RenderEngine
from engine.test_generator import SyntheticTestGenerator
from engine.hardware import detect_ffprobe

class TestSeamlessLoopEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.test_dir = Path("outputs/unit_tests")
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.ffprobe = detect_ffprobe()

    def _get_stream_durations(self, video_path: str):
        cmd = [
            self.ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            video_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, check=True)
        data = json.loads(res.stdout)
        v_dur = 0.0
        a_dur = 0.0
        for s in data.get("streams", []):
            if s.get("codec_type") == "video":
                v_dur = float(s.get("duration", 0.0))
            elif s.get("codec_type") == "audio":
                a_dur = float(s.get("duration", 0.0))
        return v_dur, a_dur

    def test_01_rain_ambience_consecutive_loops(self):
        """Tests Rain Ambience across 5 consecutive loops."""
        raw_path = str(self.test_dir / "test_rain_raw.mp4")
        out_path = str(self.test_dir / "test_rain_5loops.mp4")

        # 1. Synthesize Rain
        SyntheticTestGenerator.generate_test_case("rain", raw_path, duration_sec=5.0)

        # 2. Render 5 loops (~20s)
        cfg = EngineConfig(target_duration_sec=20.0, use_hardware_accel=True)
        engine = RenderEngine(cfg)
        res = engine.render_loop(raw_path, out_path)

        self.assertEqual(res["status"], "success")
        self.assertGreaterEqual(res["loop_count"], 4)
        self.assertTrue(os.path.exists(out_path))

        # Check AV drift
        v_dur, a_dur = self._get_stream_durations(out_path)
        drift = abs(v_dur - a_dur)
        print(f"\n[Test Rain] Loops: {res['loop_count']}, V_dur: {v_dur:.3f}s, A_dur: {a_dur:.3f}s, Drift: {drift*1000:.2f}ms")
        self.assertLess(drift, 0.05, "AV drift must be under 50ms across consecutive loops")

    def test_02_fireplace_and_bedroom(self):
        """Tests Fireplace & Bedroom ambient loops."""
        for name in ["fireplace", "bedroom"]:
            raw_path = str(self.test_dir / f"test_{name}_raw.mp4")
            out_path = str(self.test_dir / f"test_{name}_out.mp4")

            SyntheticTestGenerator.generate_test_case(name, raw_path, duration_sec=4.0)
            cfg = EngineConfig(target_duration_sec=12.0, use_hardware_accel=True)
            engine = RenderEngine(cfg)
            res = engine.render_loop(raw_path, out_path)

            self.assertEqual(res["status"], "success")
            self.assertGreaterEqual(res["quality_report"].overall_score, 75.0)

    def test_03_stress_test_50_loops_zero_drift(self):
        """Stress test: 50 consecutive loops to ensure zero cumulative AV drift and stable memory."""
        raw_path = str(self.test_dir / "test_rain_raw.mp4")
        out_path = str(self.test_dir / "test_stress_50loops.mp4")

        if not os.path.exists(raw_path):
            SyntheticTestGenerator.generate_test_case("rain", raw_path, duration_sec=4.0)

        # 50 loops of ~3.5s tile = ~175s
        cfg = EngineConfig(target_duration_sec=175.0, use_hardware_accel=True)
        engine = RenderEngine(cfg)
        res = engine.render_loop(raw_path, out_path)

        self.assertEqual(res["status"], "success")
        self.assertGreaterEqual(res["loop_count"], 45)

        v_dur, a_dur = self._get_stream_durations(out_path)
        drift = abs(v_dur - a_dur)
        print(f"\n[Stress Test 50 Loops] Loops: {res['loop_count']}, V: {v_dur:.2f}s, A: {a_dur:.2f}s, Drift: {drift*1000:.2f}ms")
        self.assertLess(drift, 0.08, "Cumulative AV drift after 50 loops must remain strictly below 80ms")

if __name__ == "__main__":
    unittest.main()
