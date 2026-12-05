"""
FastAPI Server Backend for Riuma Seamless Video & Audio Loop Engine
"""
import os
import sys
import json
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any

# Ensure UTF-8 console on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from fastapi import FastAPI, UploadFile, File, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from engine.config import EngineConfig, LoopMode, LoopCandidate
from engine.hardware import get_optimal_encoders
from engine.video_analyzer import VideoAnalyzer
from engine.audio_analyzer import AudioAnalyzer
from engine.loop_point_detector import LoopPointDetector
from engine.quality_analyzer import QualityAnalyzer
from engine.render_engine import RenderEngine
from engine.test_generator import SyntheticTestGenerator

app = FastAPI(title="Riuma Seamless Video & Audio Loop Engine")

# Base paths
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "web" / "static"
TEMPLATE_DIR = BASE_DIR / "web" / "templates"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

ALLOWED_MEDIA_ROOTS = (UPLOAD_DIR.resolve(), OUTPUT_DIR.resolve())


def resolve_safe_media_path(raw_path: str) -> Path:
    """Resolve a user-supplied path and verify it resides inside UPLOAD_DIR or OUTPUT_DIR."""
    if not raw_path or not raw_path.strip():
        raise HTTPException(status_code=400, detail="Media path is required")

    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = BASE_DIR / candidate

    try:
        resolved = candidate.resolve()
    except OSError as exc:
        raise HTTPException(status_code=400, detail="Invalid media path") from exc

    if not any(resolved.is_relative_to(root) for root in ALLOWED_MEDIA_ROOTS):
        raise HTTPException(
            status_code=403,
            detail="Access denied: path must reside within uploads or outputs directory",
        )

    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return resolved

# Mount static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Global progress queue for SSE updates
progress_queues = []

def notify_progress(pct: float, msg: str):
    data = json.dumps({"percent": pct, "message": msg})
    for q in progress_queues:
        try:
            q.put_nowait(data)
        except Exception:
            pass

class SampleRequest(BaseModel):
    name: str

class AnalyzeRequest(BaseModel):
    path: str
    candidates: int = 5

class RenderPayload(BaseModel):
    path: str
    candidate: Optional[Dict[str, Any]] = None
    duration: float = 60.0
    mode: str = "auto"
    crossfade: Optional[float] = None
    audio_crossfade: Optional[float] = None
    smart_loop: bool = True
    motion_comp: bool = True
    color_match: bool = True
    audio_loop: bool = True
    zero_crossing: bool = True
    loudnorm: bool = True
    randomize: bool = False
    hardware_accel: bool = True

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = TEMPLATE_DIR / "index.html"
    return HTMLResponse(content=index_file.read_text(encoding="utf-8"))

@app.get("/api/hardware")
async def get_hardware():
    return get_optimal_encoders()

@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    save_path = (UPLOAD_DIR / filename).resolve()
    if not save_path.is_relative_to(UPLOAD_DIR.resolve()):
        raise HTTPException(status_code=403, detail="Invalid upload path")
    with open(save_path, "wb") as f:
        content = await file.read()
        f.write(content)
    return {"path": str(save_path), "filename": filename}

@app.post("/api/sample")
async def generate_sample(req: SampleRequest):
    safe_name = Path(req.name).name
    if not safe_name or safe_name != req.name or "/" in req.name or "\\" in req.name:
        raise HTTPException(status_code=400, detail="Invalid sample name")
    out_path = (UPLOAD_DIR / f"sample_{safe_name}.mp4").resolve()
    if not out_path.is_relative_to(UPLOAD_DIR.resolve()):
        raise HTTPException(status_code=403, detail="Invalid sample output path")
    SyntheticTestGenerator.generate_test_case(safe_name, str(out_path), duration_sec=6.0)
    return {"path": str(out_path), "filename": out_path.name}

@app.post("/api/analyze")
async def analyze_video(req: AnalyzeRequest):
    safe_path = str(resolve_safe_media_path(req.path))

    v_analyzer = VideoAnalyzer(safe_path)
    v_info = v_analyzer.analyze()

    a_analyzer = AudioAnalyzer(safe_path)
    a_info = a_analyzer.analyze()

    detector = LoopPointDetector(safe_path, v_info.fps, v_info.duration, v_info.total_frames)
    candidates = detector.find_candidates(top_k=req.candidates, motion_intensity=v_info.motion_intensity)

    quality_report = QualityAnalyzer.evaluate(candidates[0], has_audio=a_info.has_audio)

    return {
        "video": v_info.__dict__,
        "audio": a_info.__dict__,
        "candidates": [c.__dict__ for c in candidates],
        "quality_report": {
            "overall_score": quality_report.overall_score,
            "rating": quality_report.rating.value,
            "details": quality_report.details,
            "warnings": quality_report.warnings
        }
    }

@app.post("/api/preview")
async def generate_preview(payload: RenderPayload):
    safe_path = str(resolve_safe_media_path(payload.path))

    cfg = EngineConfig(
        loop_mode=LoopMode(payload.mode),
        transition_duration=payload.crossfade,
        audio_crossfade_duration=payload.audio_crossfade,
        motion_compensation=payload.motion_comp,
        color_matching=payload.color_match,
        audio_seamless=payload.audio_loop,
        zero_crossing=payload.zero_crossing,
        loudness_normalization=payload.loudnorm,
        use_hardware_accel=payload.hardware_accel,
        preview_mode=True
    )
    engine = RenderEngine(cfg)

    seamless_out = str(OUTPUT_DIR / "preview_seamless.mp4")
    raw_out = str(OUTPUT_DIR / "preview_raw.mp4")

    cand_obj = None
    if payload.candidate:
        c_dict = dict(payload.candidate)
        if "loop_mode" in c_dict and isinstance(c_dict["loop_mode"], str):
            c_dict["loop_mode"] = LoopMode(c_dict["loop_mode"])
        cand_obj = LoopCandidate(**c_dict)

    loop = asyncio.get_event_loop()
    try:
        res = await loop.run_in_executor(
            None, 
            lambda: engine.generate_preview_comparison(
                safe_path, seamless_out, raw_out, candidate=cand_obj,
                on_progress=notify_progress
            )
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Preview generation failed: {str(e)}")

    return {
        "seamless_preview": res["seamless_preview"],
        "raw_preview": res["raw_preview"],
        "quality_report": {
            "overall_score": res["quality_report"].overall_score,
            "rating": res["quality_report"].rating.value
        }
    }

@app.get("/api/render/progress")
async def render_progress_sse():
    q = asyncio.Queue()
    progress_queues.append(q)

    async def event_generator():
        try:
            while True:
                msg = await q.get()
                yield f"data: {msg}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            if q in progress_queues:
                progress_queues.remove(q)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/api/render")
async def render_final_video(payload: RenderPayload):
    safe_path = str(resolve_safe_media_path(payload.path))

    cfg = EngineConfig(
        loop_mode=LoopMode(payload.mode),
        target_duration_sec=payload.duration,
        transition_duration=payload.crossfade,
        audio_crossfade_duration=payload.audio_crossfade,
        motion_compensation=payload.motion_comp,
        color_matching=payload.color_match,
        audio_seamless=payload.audio_loop,
        zero_crossing=payload.zero_crossing,
        loudness_normalization=payload.loudnorm,
        ambient_randomization=payload.randomize,
        use_hardware_accel=payload.hardware_accel,
        preview_mode=False
    )
    engine = RenderEngine(cfg)

    out_name = f"seamless_loop_{int(payload.duration)}s.mp4"
    output_path = str(OUTPUT_DIR / out_name)

    cand_obj = None
    if payload.candidate:
        c_dict = dict(payload.candidate)
        if "loop_mode" in c_dict and isinstance(c_dict["loop_mode"], str):
            c_dict["loop_mode"] = LoopMode(c_dict["loop_mode"])
        cand_obj = LoopCandidate(**c_dict)

    loop = asyncio.get_event_loop()
    try:
        res = await loop.run_in_executor(
            None,
            lambda: engine.render_loop(
                safe_path, output_path, candidate=cand_obj,
                on_progress=notify_progress
            )
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Render failed: {str(e)}")

    return {
        "output_path": res["output_path"],
        "target_duration_sec": res["target_duration_sec"],
        "loop_count": res["loop_count"],
        "tile_duration_sec": res["tile_duration_sec"],
        "encoder_used": res["encoder_used"]
    }

@app.get("/api/stream")
async def stream_media(path: str, request: Request):
    safe_path = resolve_safe_media_path(path)

    file_size = safe_path.stat().st_size
    range_header = request.headers.get("range")

    if range_header:
        # HTTP 206 Partial Content for video seeking & smooth buffering
        bytes_str = range_header.replace("bytes=", "")
        start_str, end_str = bytes_str.split("-") if "-" in bytes_str else (bytes_str, "")
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        if start < 0 or end >= file_size or start > end:
            raise HTTPException(status_code=416, detail="Requested range not satisfiable")
        length = end - start + 1

        def iterfile():
            with open(safe_path, "rb") as f:
                f.seek(start)
                yield f.read(length)

        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(length),
            "Content-Type": "video/mp4",
        }
        return StreamingResponse(iterfile(), status_code=206, headers=headers)

    return FileResponse(str(safe_path), media_type="video/mp4")

if __name__ == "__main__":
    import uvicorn
    print("\n[INFO] Menjalankan Riuma Seamless Video & Audio Loop Engine di http://127.0.0.1:8000\n")
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=False)
