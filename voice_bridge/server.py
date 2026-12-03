import asyncio
import ctypes
import json
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

if sys.stdout is None or sys.stderr is None:
    _log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bridge.log")
    _log_f = open(_log_path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_f
    if sys.stderr is None:
        sys.stderr = _log_f

import aiohttp
import av
import edge_tts
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
import pyttsx3
import uvicorn

HOST = "127.0.0.1"
PORT = 3900
SAMPLE_RATE = 24000
DEFAULT_VOICE = "en-GB-RyanNeural"

VOICES = [
    {"voice_id": "en-GB-RyanNeural", "id": "en-GB-RyanNeural", "name": "Jarvis (Ryan UK)", "type": "profile"},
    {"voice_id": "en-US-AndrewNeural", "id": "en-US-AndrewNeural", "name": "Andrew (US)", "type": "profile"},
    {"voice_id": "en-GB-SoniaNeural", "id": "en-GB-SoniaNeural", "name": "Sonia (UK)", "type": "profile"},
    {"voice_id": "sapi-local", "id": "sapi-local", "name": "Offline Windows Voice", "type": "profile"},
]
VALID_EDGE_VOICES = {v["voice_id"] for v in VOICES if v["voice_id"] != "sapi-local"}

app = FastAPI(title="Jarvis Voice Bridge")
_sapi_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sapi")
_edge_connector: aiohttp.TCPConnector | None = None
FIRST_CHUNK_BYTES = 2048
STREAM_CHUNK_BYTES = 16384


def _get_edge_connector() -> aiohttp.TCPConnector:
    """Reuse DNS cache and keep-alive connections to Microsoft Edge TTS."""
    global _edge_connector
    if _edge_connector is None or _edge_connector.closed:
        _edge_connector = aiohttp.TCPConnector(limit=16, keepalive_timeout=120, ttl_dns_cache=300)
    return _edge_connector


def _frame_pcm(rf: av.AudioFrame) -> bytes:
    """Return unpadded 16-bit little-endian PCM bytes for a resampled frame."""
    return rf.to_ndarray().astype("<i2").tobytes()


def _synthesize_sapi_pcm(text: str) -> bytes:
    """Offline Windows SAPI5 fallback returning 24kHz s16le mono PCM bytes."""
    try:
        ctypes.windll.ole32.CoInitialize(None)
    except Exception:
        pass

    fd, wav_path = tempfile.mkstemp(suffix=".wav", prefix="jarvis_sapi_")
    os.close(fd)
    try:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices") or []
        for v in voices:
            if "GB" in v.id or "Great Britain" in v.name:
                engine.setProperty("voice", v.id)
                break
        engine.setProperty("rate", 195)
        engine.save_to_file(text, wav_path)
        engine.runAndWait()
        engine.stop()

        resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
        chunks: list[bytes] = []
        with av.open(wav_path) as container:
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    chunks.append(_frame_pcm(rf))
            for rf in resampler.resample(None):
                chunks.append(_frame_pcm(rf))
        return b"".join(chunks)
    finally:
        try:
            os.remove(wav_path)
        except OSError:
            pass


async def _stream_edge_pcm(text: str, voice: str, ws: WebSocket) -> bool:
    """Stream unpadded 24kHz s16le mono PCM over ws using edge_tts + PyAV."""
    if voice not in VALID_EDGE_VOICES:
        voice = DEFAULT_VOICE

    comm = edge_tts.Communicate(text, voice, rate="+14%", connector=_get_edge_connector())
    codec = av.CodecContext.create("mp3", "r")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    pending = bytearray()
    sent_any = False

    async def push_frames(frames):
        nonlocal sent_any
        for frame in frames:
            for rf in resampler.resample(frame):
                pending.extend(_frame_pcm(rf))
        threshold = STREAM_CHUNK_BYTES if sent_any else FIRST_CHUNK_BYTES
        while len(pending) >= threshold:
            chunk = bytes(pending[:threshold])
            del pending[:threshold]
            await ws.send_bytes(chunk)
            sent_any = True
            threshold = STREAM_CHUNK_BYTES

    async for msg in comm.stream():
        if msg.get("type") != "audio":
            continue
        data = msg.get("data")
        if not data:
            continue
        for pkt in codec.parse(data):
            await push_frames(codec.decode(pkt))

    for pkt in codec.parse(b""):
        await push_frames(codec.decode(pkt))
    await push_frames(codec.decode(None))

    for rf in resampler.resample(None):
        pending.extend(_frame_pcm(rf))

    even_len = len(pending) & ~1
    if even_len:
        await ws.send_bytes(bytes(pending[:even_len]))
        sent_any = True

    return sent_any


@app.on_event("startup")
async def _warmup_edge():
    async def _run():
        try:
            comm = edge_tts.Communicate("Ok.", DEFAULT_VOICE, rate="+14%", connector=_get_edge_connector())
            async for _ in comm.stream():
                break
        except Exception:
            pass
    asyncio.create_task(_run())


@app.get("/health")
async def health():
    return JSONResponse({"status": "ok"}, headers={"x-omnivoice-backend": "1"})


@app.get("/engines/tts")
async def engines_tts():
    return {
        "active": "edge-neural",
        "backends": [
            {
                "id": "edge-neural",
                "name": "Unlimited Edge Neural + Offline SAPI",
                "available": True,
            }
        ],
    }


@app.get("/v1/audio/voices")
async def list_voices():
    return {"voices": VOICES}


@app.websocket("/ws/tts")
async def ws_tts(ws: WebSocket):
    await ws.accept()
    loop = asyncio.get_running_loop()
    try:
        while True:
            raw = await ws.receive_text()
            try:
                req = json.loads(raw)
            except json.JSONDecodeError:
                await ws.send_text(json.dumps({"type": "error", "detail": "Invalid JSON payload"}))
                continue

            text = str(req.get("text") or "").strip()
            voice = str(req.get("voice") or DEFAULT_VOICE).strip() or DEFAULT_VOICE

            await ws.send_text(json.dumps({"type": "start", "sample_rate": SAMPLE_RATE}))
            if not text:
                await ws.send_text(json.dumps({"type": "done"}))
                continue

            sent = False
            if voice != "sapi-local":
                try:
                    sent = await asyncio.wait_for(_stream_edge_pcm(text, voice, ws), timeout=12.0)
                except Exception:
                    sent = False

            if not sent:
                pcm = await loop.run_in_executor(_sapi_executor, _synthesize_sapi_pcm, text)
                if len(pcm) % 2:
                    pcm = pcm[:-1]
                chunk_size = 8192
                for i in range(0, len(pcm), chunk_size):
                    await ws.send_bytes(pcm[i : i + chunk_size])

            await ws.send_text(json.dumps({"type": "done"}))
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex((HOST, PORT)) == 0:
            sys.exit(0)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning", log_config=None)
