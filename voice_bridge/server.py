import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager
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
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.websockets import WebSocketState
import uvicorn

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from creator_profile import load_creator, render_creator_html, save_creator

HOST = "127.0.0.1"
PORT = 3900
SAMPLE_RATE = 24000
DEFAULT_VOICE = "en-GB-RyanNeural"
EDGE_RATE = "+16%"
FIRST_AUDIO_TIMEOUT = 3.5
TOTAL_EDGE_TIMEOUT = 12.0
CACHE_MAX_ITEMS = 128
CACHE_MAX_CHARS = 160
KEEPALIVE_INTERVAL = 90.0

VOICES = [
    {"voice_id": "en-GB-RyanNeural", "id": "en-GB-RyanNeural", "name": "Jarvis (Ryan UK)", "type": "profile"},
    {"voice_id": "en-US-AndrewNeural", "id": "en-US-AndrewNeural", "name": "Andrew (US)", "type": "profile"},
    {"voice_id": "en-GB-SoniaNeural", "id": "en-GB-SoniaNeural", "name": "Sonia (UK)", "type": "profile"},
    {"voice_id": "sapi-local", "id": "sapi-local", "name": "Offline Windows Voice", "type": "profile"},
]
VALID_EDGE_VOICES = {v["voice_id"] for v in VOICES if v["voice_id"] != "sapi-local"}

_sapi_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sapi")
_edge_connector: aiohttp.TCPConnector | None = None
_pcm_cache: OrderedDict[tuple[str, str], bytes] = OrderedDict()
_keepalive_task: asyncio.Task | None = None
FIRST_CHUNK_BYTES = 1024
STREAM_CHUNK_BYTES = 8192


def _get_edge_connector() -> aiohttp.TCPConnector:
    """Reuse DNS cache and keep-alive connections to Microsoft Edge TTS."""
    global _edge_connector
    if _edge_connector is None or _edge_connector.closed:
        _edge_connector = aiohttp.TCPConnector(
            limit=16,
            keepalive_timeout=300,
            ttl_dns_cache=600,
            use_dns_cache=True,
        )
    return _edge_connector


def _cache_get(voice: str, text: str) -> bytes | None:
    key = (voice, text)
    pcm = _pcm_cache.get(key)
    if pcm is not None:
        _pcm_cache.move_to_end(key)
    return pcm


def _cache_put(voice: str, text: str, pcm: bytes) -> None:
    if not pcm or len(text) > CACHE_MAX_CHARS:
        return
    key = (voice, text)
    _pcm_cache[key] = pcm
    _pcm_cache.move_to_end(key)
    while len(_pcm_cache) > CACHE_MAX_ITEMS:
        _pcm_cache.popitem(last=False)


def _frame_pcm(rf: av.AudioFrame) -> bytes:
    """Return unpadded 16-bit little-endian PCM bytes for a resampled frame."""
    return rf.to_ndarray().astype("<i2").tobytes()


def _warmup_sapi() -> None:
    """Initialize COM + SAPI5 on the dedicated fallback thread."""
    try:
        ctypes.windll.ole32.CoInitialize(None)
    except Exception:
        pass
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.stop()
    except Exception:
        pass


def _synthesize_sapi_pcm(text: str) -> bytes:
    """Offline Windows SAPI5 fallback returning 24kHz s16le mono PCM bytes."""
    import pyttsx3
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
        engine.setProperty("rate", 205)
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


async def _send_bytes_safe(ws: WebSocket, data: bytes) -> bool:
    if ws.client_state != WebSocketState.CONNECTED:
        return False
    try:
        await ws.send_bytes(data)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _send_text_safe(ws: WebSocket, data: str) -> bool:
    if ws.client_state != WebSocketState.CONNECTED:
        return False
    try:
        await ws.send_text(data)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False


async def _synthesize_edge_to_cache(text: str, voice: str = DEFAULT_VOICE) -> None:
    """Pre-synthesize a short phrase into the in-memory PCM cache."""
    if _cache_get(voice, text) is not None:
        return
    comm = edge_tts.Communicate(text, voice, rate=EDGE_RATE, connector=_get_edge_connector())
    codec = av.CodecContext.create("mp3", "r")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    buf = bytearray()
    async for msg in comm.stream():
        if msg.get("type") != "audio":
            continue
        data = msg.get("data")
        if not data:
            continue
        for pkt in codec.parse(data):
            for frame in codec.decode(pkt):
                for rf in resampler.resample(frame):
                    buf.extend(_frame_pcm(rf))
    for pkt in codec.parse(b""):
        for frame in codec.decode(pkt):
            for rf in resampler.resample(frame):
                buf.extend(_frame_pcm(rf))
    for frame in codec.decode(None):
        for rf in resampler.resample(frame):
            buf.extend(_frame_pcm(rf))
    for rf in resampler.resample(None):
        buf.extend(_frame_pcm(rf))
    even_len = len(buf) & ~1
    if even_len:
        _cache_put(voice, text, bytes(buf[:even_len]))


async def _stream_edge_pcm(text: str, voice: str, ws: WebSocket) -> bool:
    """Stream unpadded 24kHz s16le mono PCM over ws using edge_tts + PyAV."""
    if voice not in VALID_EDGE_VOICES:
        voice = DEFAULT_VOICE

    cached = _cache_get(voice, text)
    if cached is not None:
        for i in range(0, len(cached), STREAM_CHUNK_BYTES):
            if not await _send_bytes_safe(ws, cached[i : i + STREAM_CHUNK_BYTES]):
                return True
        return True

    comm = edge_tts.Communicate(text, voice, rate=EDGE_RATE, connector=_get_edge_connector())
    codec = av.CodecContext.create("mp3", "r")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
    pending = bytearray()
    cache_buf = bytearray() if len(text) <= CACHE_MAX_CHARS else None
    sent_any = False

    async def push_frames(frames) -> bool:
        nonlocal sent_any
        for frame in frames:
            for rf in resampler.resample(frame):
                pcm = _frame_pcm(rf)
                pending.extend(pcm)
                if cache_buf is not None:
                    cache_buf.extend(pcm)
        threshold = STREAM_CHUNK_BYTES if sent_any else FIRST_CHUNK_BYTES
        while len(pending) >= threshold:
            chunk = bytes(pending[:threshold])
            del pending[:threshold]
            if not await _send_bytes_safe(ws, chunk):
                return False
            sent_any = True
            threshold = STREAM_CHUNK_BYTES
        return True

    stream_iter = comm.stream().__aiter__()
    while True:
        try:
            msg = await asyncio.wait_for(
                stream_iter.__anext__(),
                timeout=TOTAL_EDGE_TIMEOUT if sent_any else FIRST_AUDIO_TIMEOUT,
            )
        except StopAsyncIteration:
            break
        if msg.get("type") != "audio":
            continue
        data = msg.get("data")
        if not data:
            continue
        for pkt in codec.parse(data):
            if not await push_frames(codec.decode(pkt)):
                return True

    for pkt in codec.parse(b""):
        if not await push_frames(codec.decode(pkt)):
            return True
    if not await push_frames(codec.decode(None)):
        return True

    for rf in resampler.resample(None):
        pcm = _frame_pcm(rf)
        pending.extend(pcm)
        if cache_buf is not None:
            cache_buf.extend(pcm)

    even_len = len(pending) & ~1
    if even_len:
        await _send_bytes_safe(ws, bytes(pending[:even_len]))
        sent_any = True

    if sent_any and cache_buf is not None:
        cache_even = len(cache_buf) & ~1
        if cache_even:
            _cache_put(voice, text, bytes(cache_buf[:cache_even]))

    return sent_any


async def _keepalive_loop() -> None:
    """Pre-warm Edge TTS phrases on startup and periodically keep the pool warm."""
    for phrase in ("Hm.", "Ok.", "On it."):
        try:
            await asyncio.wait_for(_synthesize_edge_to_cache(phrase, DEFAULT_VOICE), timeout=6.0)
        except Exception:
            pass
    while True:
        await asyncio.sleep(KEEPALIVE_INTERVAL)
        try:
            comm = edge_tts.Communicate("Hm.", DEFAULT_VOICE, rate=EDGE_RATE, connector=_get_edge_connector())
            async for msg in comm.stream():
                if msg.get("type") == "audio":
                    break
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _keepalive_task
    loop = asyncio.get_running_loop()
    loop.run_in_executor(_sapi_executor, _warmup_sapi)
    _keepalive_task = asyncio.create_task(_keepalive_loop())
    try:
        yield
    finally:
        if _keepalive_task is not None:
            _keepalive_task.cancel()
        if _edge_connector is not None and not _edge_connector.closed:
            await _edge_connector.close()


app = FastAPI(title="Jarvis Voice Bridge", lifespan=lifespan)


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


@app.get("/creator", response_class=HTMLResponse)
async def creator_page():
    return HTMLResponse(render_creator_html(load_creator()))


@app.get("/api/creator")
async def api_get_creator():
    return load_creator()


@app.post("/api/creator")
async def api_save_creator(request: Request):
    payload = await request.json()
    return save_creator(payload)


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
                if not await _send_text_safe(ws, json.dumps({"type": "error", "detail": "Invalid JSON payload"})):
                    break
                continue

            text = str(req.get("text") or "").strip()
            voice = str(req.get("voice") or DEFAULT_VOICE).strip() or DEFAULT_VOICE

            if not await _send_text_safe(ws, json.dumps({"type": "start", "sample_rate": SAMPLE_RATE})):
                break
            if not text:
                if not await _send_text_safe(ws, json.dumps({"type": "done"})):
                    break
                continue

            sent = False
            if voice != "sapi-local":
                try:
                    sent = await asyncio.wait_for(_stream_edge_pcm(text, voice, ws), timeout=TOTAL_EDGE_TIMEOUT)
                except Exception:
                    sent = False

            if not sent:
                pcm = await loop.run_in_executor(_sapi_executor, _synthesize_sapi_pcm, text)
                if len(pcm) % 2:
                    pcm = pcm[:-1]
                for i in range(0, len(pcm), STREAM_CHUNK_BYTES):
                    if not await _send_bytes_safe(ws, pcm[i : i + STREAM_CHUNK_BYTES]):
                        return

            if not await _send_text_safe(ws, json.dumps({"type": "done"})):
                break
    except (WebSocketDisconnect, RuntimeError):
        pass


if __name__ == "__main__":
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex((HOST, PORT)) == 0:
            sys.exit(0)
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning", log_config=None)
