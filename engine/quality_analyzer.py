"""
Quality Analyzer: Seamlessness Metrics, Quality Rating, and Warning Diagnostics
"""
from typing import List, Dict, Any
from engine.config import LoopQualityReport, QualityRating, LoopCandidate

class QualityAnalyzer:
    @staticmethod
    def evaluate(
        candidate: LoopCandidate,
        has_audio: bool = True
    ) -> LoopQualityReport:
        """
        Computes composite seamlessness score and diagnostic warnings.
        """
        vis = candidate.visual_similarity
        motion = candidate.motion_continuity
        bright = candidate.brightness_continuity
        audio = candidate.audio_continuity if has_audio else 100.0
        loud = candidate.audio_loudness_continuity if has_audio else 100.0
        
        if has_audio:
            # Weighted average across visual and audio dimensions
            overall = (0.30 * vis + 0.25 * motion + 0.15 * bright + 0.20 * audio + 0.10 * loud)
        else:
            overall = (0.45 * vis + 0.35 * motion + 0.20 * bright)
            
        overall = round(float(overall), 1)
        
        # Rating category
        if overall >= 90.0:
            rating = QualityRating.EXCELLENT
        elif overall >= 80.0:
            rating = QualityRating.VERY_GOOD
        elif overall >= 70.0:
            rating = QualityRating.GOOD
        elif overall >= 55.0:
            rating = QualityRating.FAIR
        else:
            rating = QualityRating.POOR

        details = [
            f"Visual Similarity: {vis}%",
            f"Motion Continuity: {motion}%",
            f"Brightness Continuity: {bright}%",
        ]
        if has_audio:
            details.extend([
                f"Audio Continuity: {audio}%",
                f"Loudness Continuity: {loud}%"
            ])

        warnings: List[str] = []
        if motion < 70.0:
            warnings.append("Perbedaan arah/intensitas gerakan cukup tinggi antara awal dan akhir loop. Crossfade adaptif disarankan.")
        if bright < 75.0:
            warnings.append("Terdapat perbedaan kecerahan yang terdeteksi. Color & Brightness matching diaktifkan untuk menghaluskan transisi.")
        if has_audio and audio < 75.0:
            warnings.append("Karakter audio di titik loop memiliki variasi spektral. Zero-crossing dan equal-power crossfade akan diterapkan.")
        if overall < 70.0:
            warnings.append("Skor seamless di bawah 70%. Pertimbangkan memilih kandidat loop point lain atau memperpanjang durasi crossfade.")

        return LoopQualityReport(
            overall_score=overall,
            rating=rating,
            visual_similarity=vis,
            motion_continuity=motion,
            brightness_continuity=bright,
            audio_continuity=audio,
            loudness_continuity=loud,
            details=details,
            warnings=warnings
        )
