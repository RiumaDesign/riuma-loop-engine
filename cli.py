"""
Riuma Seamless Video & Audio Loop Engine - Command Line Interface
"""
import argparse
import sys
import os
from pathlib import Path

# Force UTF-8 on Windows console for Rich
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeRemainingColumn

from engine.config import EngineConfig, LoopMode
from engine.video_analyzer import VideoAnalyzer
from engine.audio_analyzer import AudioAnalyzer
from engine.loop_point_detector import LoopPointDetector
from engine.quality_analyzer import QualityAnalyzer
from engine.render_engine import RenderEngine
from engine.test_generator import SyntheticTestGenerator
from engine.hardware import get_optimal_encoders

console = Console()

def cmd_analyze(args):
    video_path = args.input
    if not os.path.exists(video_path):
        console.print(f"[red]Error: File {video_path} not found![/red]")
        sys.exit(1)

    console.print(Panel(f"[bold cyan]🔍 Menganalisis Media:[/bold cyan] {video_path}", border_style="cyan"))

    with console.status("[cyan]Membaca karakteristik video & audio...[/cyan]"):
        v_analyzer = VideoAnalyzer(video_path)
        v_info = v_analyzer.analyze()
        
        a_analyzer = AudioAnalyzer(video_path)
        a_info = a_analyzer.analyze()

        detector = LoopPointDetector(video_path, v_info.fps, v_info.duration, v_info.total_frames)
        candidates = detector.find_candidates(top_k=args.candidates, motion_intensity=v_info.motion_intensity)

    # Display Video specs
    v_table = Table(title="📊 Video Characteristics", header_style="bold magenta")
    v_table.add_column("Property", style="dim")
    v_table.add_column("Value", style="bold")
    v_table.add_row("Duration", f"{v_info.duration:.2f} s")
    v_table.add_row("Resolution", f"{v_info.width}x{v_info.height}")
    v_table.add_row("FPS", f"{v_info.fps:.2f}")
    v_table.add_row("Codec", f"{v_info.codec} ({v_info.bitrate_kbps:.1f} kbps)")
    v_table.add_row("Motion Intensity", f"{v_info.motion_intensity * 100:.1f}%")
    v_table.add_row("Brightness Stability", f"{v_info.brightness_stability * 100:.1f}%")
    v_table.add_row("Scene Changes", str(v_info.scene_changes_detected))
    v_table.add_row("Recommended Mode", v_info.recommended_mode.value.upper())
    console.print(v_table)

    # Display Audio specs
    if a_info.has_audio:
        a_table = Table(title="🎵 Audio Characteristics", header_style="bold green")
        a_table.add_column("Property", style="dim")
        a_table.add_column("Value", style="bold")
        a_table.add_row("Loudness (LUFS)", f"{a_info.lufs_loudness:.1f} LUFS")
        a_table.add_row("Peak Level", f"{a_info.peak_db:.1f} dBFS")
        a_table.add_row("RMS Energy", f"{a_info.rms_energy:.4f}")
        a_table.add_row("Zero Crossing Rate", f"{a_info.zero_crossing_rate:.4f}")
        a_table.add_row("Noise Stability", f"{a_info.background_noise_stability * 100:.1f}%")
        console.print(a_table)

    # Display Candidate Loop Points
    c_table = Table(title="🎯 Smart Loop Point Candidates", header_style="bold yellow")
    c_table.add_column("Rank", justify="center")
    c_table.add_column("Window (Start -> End)", justify="center")
    c_table.add_column("Visual Sim", justify="right")
    c_table.add_column("Motion Cont", justify="right")
    c_table.add_column("Brightness", justify="right")
    c_table.add_column("Adaptive XFade", justify="right")
    c_table.add_column("Overall Score", justify="right", style="bold green")

    for c in candidates:
        c_table.add_row(
            f"#{c.candidate_id}",
            f"{c.start_time:.2f}s ➔ {c.end_time:.2f}s",
            f"{c.visual_similarity:.1f}%",
            f"{c.motion_continuity:.1f}%",
            f"{c.brightness_continuity:.1f}%",
            f"{c.recommended_transition_sec:.2f}s",
            f"{c.overall_score:.1f}%"
        )
    console.print(c_table)

    # Top Candidate Quality Report
    top = candidates[0]
    report = QualityAnalyzer.evaluate(top, has_audio=a_info.has_audio)
    console.print(Panel(
        f"[bold]Kandidat Terbaik:[/bold] #{top.candidate_id} ({top.start_time:.2f}s - {top.end_time:.2f}s)\n"
        f"[bold]Rating:[/bold] [yellow]{report.rating.value}[/yellow] (Skor: [green]{report.overall_score}%[/green])\n"
        + ("\n".join(f"[dim]• {d}[/dim]" for d in report.details)),
        title="🏆 Seamless Loop Quality Score",
        border_style="green"
    ))

    if report.warnings:
        for w in report.warnings:
            console.print(f"[yellow]⚠️ {w}[/yellow]")

def cmd_preview(args):
    video_path = args.input
    out_dir = Path("outputs")
    out_dir.mkdir(exist_ok=True)
    
    seamless_out = str(out_dir / "preview_seamless.mp4")
    raw_out = str(out_dir / "preview_raw_comparison.mp4")

    console.print(Panel(f"[bold cyan]🎬 Menghasilkan Loop Preview (A/B Comparison)[/bold cyan]\nInput: {video_path}", border_style="cyan"))

    cfg = EngineConfig(
        loop_mode=LoopMode(args.mode),
        transition_duration=args.crossfade if args.crossfade > 0 else None,
        use_hardware_accel=not args.no_hw
    )
    engine = RenderEngine(cfg)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]Processing preview...", total=100)
        
        def update_p(pct, msg):
            progress.update(task, completed=pct, description=f"[cyan]{msg}[/cyan]")

        res = engine.generate_preview_comparison(
            video_path, seamless_out, raw_out, on_progress=update_p
        )

    console.print(Panel(
        f"[bold green]✅ Preview berhasil dihasilkan![/bold green]\n\n"
        f"• Seamless Loop: [cyan]{res['seamless_preview']}[/cyan]\n"
        f"• Original Raw Cut (Comparison): [yellow]{res['raw_preview']}[/yellow]\n"
        f"• Quality Rating: [yellow]{res['quality_report'].rating.value}[/yellow] ({res['quality_report'].overall_score}%)",
        border_style="green"
    ))

def cmd_render(args):
    video_path = args.input
    output_path = args.output
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    console.print(Panel(
        f"[bold cyan]🚀 Memulai Render Seamless Loop Video[/bold cyan]\n"
        f"Input: {video_path}\n"
        f"Output: {output_path}\n"
        f"Target Durasi: {args.duration} detik ({args.duration/60:.1f} menit)",
        border_style="cyan"
    ))

    cfg = EngineConfig(
        loop_mode=LoopMode(args.mode),
        target_duration_sec=float(args.duration),
        transition_duration=args.crossfade if args.crossfade > 0 else None,
        audio_seamless=not args.no_audio_loop,
        micro_fade_ms=args.micro_fade,
        loudness_normalization=not args.no_loudnorm,
        target_lufs=args.lufs,
        use_hardware_accel=not args.no_hw
    )
    engine = RenderEngine(cfg)

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console
    ) as progress:
        task = progress.add_task("[cyan]Rendering loop...", total=100)
        
        def update_p(pct, msg):
            progress.update(task, completed=pct, description=f"[cyan]{msg}[/cyan]")

        res = engine.render_loop(video_path, output_path, on_progress=update_p)

    rep = res["quality_report"]
    console.print(Panel(
        f"[bold green]🎉 Video Seamless Berhasil Dibuat![/bold green]\n\n"
        f"• File Output: [cyan]{output_path}[/cyan]\n"
        f"• Total Loop: [bold]{res['loop_count']}[/bold] kali pengulangan kontinu\n"
        f"• Durasi Final: [bold]{res['target_duration_sec']:.1f} detik[/bold]\n"
        f"• Akselerasi: [bold]{res['encoder_used']}[/bold]\n"
        f"• Seamless Score: [yellow]{rep.rating.value}[/yellow] ([green]{rep.overall_score}%[/green])",
        border_style="green"
    ))

def cmd_test(args):
    console.print(Panel("[bold cyan]🧪 Menjalankan Synthetic Acceptance Tests[/bold cyan]", border_style="cyan"))
    out_dir = Path("outputs/tests")
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = ["rain", "fireplace", "bedroom", "ocean"]
    for case in cases:
        console.print(f"\n[bold magenta]=== Test Case: {case.upper()} ===[/bold magenta]")
        raw_video = str(out_dir / f"test_{case}_raw.mp4")
        loop_video = str(out_dir / f"test_{case}_seamless_30s.mp4")
        
        console.print(f"[cyan]1. Membuat video sintetis {case}...[/cyan]")
        SyntheticTestGenerator.generate_test_case(case, raw_video, duration_sec=5.0)
        
        console.print(f"[cyan]2. Merender seamless loop 30 detik (6 loops)...[/cyan]")
        cfg = EngineConfig(target_duration_sec=30.0, use_hardware_accel=True)
        engine = RenderEngine(cfg)
        res = engine.render_loop(raw_video, loop_video)
        
        rep = res["quality_report"]
        console.print(f"[green]✓ {case.upper()}: {res['loop_count']} loops, Skor: {rep.overall_score}% ({rep.rating.value})[/green]")

def main():
    parser = argparse.ArgumentParser(description="Riuma Seamless Video & Audio Loop Engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Analyze
    p_ana = subparsers.add_parser("analyze", help="Analisis video & deteksi loop point")
    p_ana.add_argument("-i", "--input", required=True, help="Path ke file video input")
    p_ana.add_argument("-k", "--candidates", type=int, default=5, help="Jumlah kandidat loop point (default: 5)")
    p_ana.set_defaults(func=cmd_analyze)

    # Preview
    p_prev = subparsers.add_parser("preview", help="Preview cepat 2 loop dengan A/B comparison")
    p_prev.add_argument("-i", "--input", required=True, help="Path ke video input")
    p_prev.add_argument("-m", "--mode", default="auto", choices=["auto", "crossfade", "ping_pong", "hybrid"])
    p_prev.add_argument("-x", "--crossfade", type=float, default=0.0, help="Durasi crossfade manual (detik, 0 = auto)")
    p_prev.add_argument("--no-hw", action="store_true", help="Nonaktifkan GPU NVENC (gunakan CPU)")
    p_prev.set_defaults(func=cmd_preview)

    # Render
    p_rend = subparsers.add_parser("render", help="Render video seamless panjang")
    p_rend.add_argument("-i", "--input", required=True, help="Path ke video input")
    p_rend.add_argument("-o", "--output", default="outputs/seamless_output.mp4", help="Path file output")
    p_rend.add_argument("-d", "--duration", type=float, default=60.0, help="Durasi target dalam detik (contoh: 3600 untuk 1 jam)")
    p_rend.add_argument("-m", "--mode", default="auto", choices=["auto", "crossfade", "ping_pong", "hybrid"])
    p_rend.add_argument("-x", "--crossfade", type=float, default=0.0, help="Durasi crossfade manual (0 = auto)")
    p_rend.add_argument("--micro-fade", type=float, default=20.0, help="Durasi audio micro-fade ms (default: 20ms)")
    p_rend.add_argument("--no-audio-loop", action="store_true", help="Nonaktifkan audio seamless looping")
    p_rend.add_argument("--no-loudnorm", action="store_true", help="Nonaktifkan loudness normalization")
    p_rend.add_argument("--lufs", type=float, default=-18.0, help="Target LUFS audio (default: -18 LUFS)")
    p_rend.add_argument("--no-hw", action="store_true", help="Gunakan CPU rendering")
    p_rend.set_defaults(func=cmd_render)

    # Test
    p_test = subparsers.add_parser("test", help="Jalankan synthetic acceptance tests")
    p_test.set_defaults(func=cmd_test)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
