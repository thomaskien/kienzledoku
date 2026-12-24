#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kienzledoku Final-Block-ASR with resident Whisper large-v3 on MLX/Metal."""

from __future__ import annotations

import argparse
import io
import json
import os
from pathlib import Path
import re
import sys
import time
import wave
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit


HOST = os.environ.get("KIENZLEDOKU_ASR_HOST", "127.0.0.1")
PORT = int(os.environ.get("KIENZLEDOKU_ASR_PORT", "8179"))
MODEL_DIR = os.environ.get("KIENZLEDOKU_WHISPER_MODEL", "")
MODEL_ID = "mlx-community/whisper-large-v3-turbo-8bit" if "turbo" in MODEL_DIR else "mlx-community/whisper-large-v3-mlx"
MAX_BYTES = int(os.environ.get("KIENZLEDOKU_ASR_MAX_BYTES", str(256 * 1024 * 1024)))
# „Mehrsprachig“ in Record. Liste und Schwelle stehen ebenso in server-windows/linux/runtime/turbo_asr.py.
MULTILINGUAL_LANGUAGES = ("en", "fr", "it", "es", "pl", "ro", "ru", "uk", "tr", "ar")
MULTILINGUAL_MIN_PROBABILITY = 0.95
# Ohne Einheit schreibt Whisper „400 zweimal täglich“ als „402 mal täglich“. Getrennt wird nur, was als Häufigkeit
# unmöglich ist: ab 101 mit 0 und 1 bis 4 am Ende oder „2,52 mal“. Regel ebenso in server-windows/linux/runtime/turbo_asr.py.
MERGED_DOSE = re.compile(
    r"(?<![\d.,])(?:(\d{1,2}|\d\.\d)0([1-4])|(\d{1,2},\d)([1-4]))\s*-?\s*mal\b"
    r"(?=\s*(?:am\s+Tag|pro\s+Tag|täglich|tgl\b))", re.I)
TIMES = {"1": "einmal", "2": "zweimal", "3": "dreimal", "4": "viermal"}

RUNTIME: dict[str, object] = {}


def json_default(value):
    if hasattr(value, "item"):
        return value.item()
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError("Nicht JSON-serialisierbar: %s" % type(value).__name__)


class InvalidVadOption(ValueError):
    pass


def parse_multipart(content_type: str, body: bytes) -> tuple[bytes, str | None, bool | None]:
    if not content_type.lower().startswith("multipart/form-data"):
        raise ValueError("Content-Type muss multipart/form-data sein")
    raw = (
        b"Content-Type: "
        + content_type.encode("ascii", errors="strict")
        + b"\r\nMIME-Version: 1.0\r\n\r\n"
        + body
    )
    message = BytesParser(policy=policy.default).parsebytes(raw)
    audio = None
    language = "de"
    vad = None
    multilingual = False
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if name == "file":
            audio = payload
        elif name == "kienzledoku_multilingual":
            value = payload.lower()
            if value not in (b"1", b"true", b"0", b"false"):
                raise ValueError("kienzledoku_multilingual erwartet einen booleschen Wert.")
            multilingual = value in (b"1", b"true")
        elif name == "language":
            language = payload.decode("utf-8", errors="strict").strip() or "de"
        elif name == "kienzlefon_vad":
            value = payload.lower()
            if value in (b"true", b"1", b"on", b"yes", b"t", b"y"):
                vad = True
            elif value in (b"false", b"0", b"off", b"no", b"f", b"n", b""):
                vad = False
            else:
                raise InvalidVadOption("kienzlefon_vad erwartet einen booleschen Wert.")
    if not audio:
        raise ValueError("Multipart-Feld 'file' fehlt oder ist leer")
    if len(language) > 16:
        raise ValueError("Sprachkennung ist zu lang")
    if language == "whisper-auto":
        language = None
    return audio, "auto" if multilingual else language, vad


def validate_pcm16_mono_16k(wav_bytes: bytes) -> tuple[bytes, float]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frame_count = wav_file.getnframes()
        compression = wav_file.getcomptype()
        frames = wav_file.readframes(frame_count)
    if (channels, sample_width, sample_rate, compression) != (1, 2, 16000, "NONE"):
        raise ValueError(
            "Erwartet wird PCM-WAV mono/16-bit/16-kHz; erhalten: "
            "Kanäle=%d, Samplebreite=%d, Rate=%d, Kompression=%s"
            % (channels, sample_width, sample_rate, compression)
        )
    return frames, frame_count / 16000.0


def pcm16_mono_16k(wav_bytes: bytes):
    import numpy as np

    frames, duration = validate_pcm16_mono_16k(wav_bytes)
    audio = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    return audio, duration


def dose_and_times(match) -> tuple[str, str]:
    if match[1]:
        return match[1] + "00", TIMES[match[2]]
    return match[3], TIMES[match[4]]


def split_merged_doses(text: str) -> str:
    return MERGED_DOSE.sub(lambda match: " ".join(dose_and_times(match)), text)


def split_merged_dose_words(words: list[dict]) -> list[dict]:
    """Wie split_merged_doses, aber in der Wortliste. Die Zeiten der Wörter bleiben erhalten."""
    for match in reversed(list(MERGED_DOSE.finditer("".join(word["word"] for word in words)))):
        dose, times = dose_and_times(match)
        position = 0
        first = last = None
        for index, word in enumerate(words):
            following = position + len(word["word"])
            if first is None and match.start() < following:
                first = index
                before = word["word"][:match.start() - position]
            if match.end() <= following:
                last = index
                after = word["word"][match.end() - position:]
                break
            position = following
        if first == last:
            words[first] = dict(words[first], word=before + dose + " " + times + after)
        else:
            words[first:last + 1] = [dict(words[first], word=before + dose),
                                     dict(words[last], word=" " + times + after)]
    return words


def normalize_result(result: dict, processing_seconds: float, duration: float, *, nested_words=False) -> dict:
    language = str(result.get("language") or "de")
    text = str(result.get("text") or "").strip()
    if language == "de":
        text = split_merged_doses(text)
    segments = []
    words = []
    for source_segment in result.get("segments") or []:
        segment = {
            "start": float(source_segment.get("start", 0.0)),
            "end": float(source_segment.get("end", 0.0)),
            "text": str(source_segment.get("text") or "").strip(),
        }
        segments.append(segment)
        found = []
        for source_word in source_segment.get("words") or []:
            word = {
                "start": float(source_word.get("start", 0.0)),
                "end": float(source_word.get("end", 0.0)),
                "word": str(source_word.get("word") or ""),
            }
            probability = source_word.get("probability")
            if isinstance(probability, (int, float)):
                word["probability"] = float(probability)
            found.append(word)
        if language == "de":
            segment["text"] = split_merged_doses(segment["text"])
            found = split_merged_dose_words(found)
        words.extend(found)
        if nested_words:
            segment["words"] = found
    return {
        "text": text,
        "language": language,
        "segments": segments,
        "words": words,
        "processing_seconds": processing_seconds,
        "rtf": (processing_seconds / duration) if duration > 0 else None,
        "duration": duration,
        "decoder": "mlx-whisper-turbo-8bit" if "turbo" in MODEL_DIR else "mlx-whisper-large-v3",
        "model": MODEL_ID,
        "device": "metal",
    }


def whisper_architecture(model):
    dims = getattr(model, 'dims', None)
    if dims is None:
        return None
    shape = tuple(getattr(dims, key, None) for key in ('n_mels','n_audio_layer','n_text_layer','n_text_state'))
    return {(128,32,32,1280):'large-v3',(128,32,4,1280):'large-v3-turbo'}.get(shape)


def speech_chunks(audio):
    # Both Mac installers place the shared Silero module and its assets here.
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from kienzledoku_vad_model import get_speech_timestamps
    return get_speech_timestamps(audio)


def decode(audio, language):
    return RUNTIME["mlx_whisper"].transcribe(
        audio, path_or_hf_repo=MODEL_DIR, language=language, word_timestamps=True,
        condition_on_previous_text=False, verbose=None, fp16=True,
    )


def decode_speech(audio, language, chunks):
    # MLX may collapse repeated utterances if disjoint regions are concatenated.
    # Decode each Silero region once, then place its words on the original clock.
    texts, segments = [], []
    for chunk in chunks:
        start, end = chunk["start"], chunk["end"]
        decoded = decode(audio[start:end], language)
        text = (decoded.get("text") or "").strip()
        if text:
            texts.append(text)
        for segment in decoded.get("segments") or []:
            for item in [segment, *(segment.get("words") or [])]:
                for key in ("start", "end"):
                    relative = max(0.0, min(float(item[key]), (end - start) / 16000))
                    item[key] = round(start / 16000 + relative, 6)
            segments.append(segment)
    return {"text": " ".join(texts), "segments": segments, "language": language}


def choose_language(probabilities, duration=0):
    """Keep the original short-answer rule. Broaden detection on longer speech."""
    foreign = {code: probabilities.get(code, 0.0) for code in MULTILINGUAL_LANGUAGES}
    if sum(foreign.values()) >= MULTILINGUAL_MIN_PROBABILITY:
        return max(foreign, key=foreign.get)
    if duration >= 2.0:
        candidates = {code: p for code, p in probabilities.items() if code != 'de'}
        if sum(candidates.values()) >= MULTILINGUAL_MIN_PROBABILITY:
            return max(candidates, key=candidates.get)
    return 'de'


def language_probabilities(audio):
    # Same steps as mlx_whisper.transcribe(language=None), but with access to
    # all probabilities. Uses the resident model; at most the first 30 seconds.
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    from mlx_whisper.transcribe import ModelHolder
    dtype = RUNTIME["mx"].float16
    model = ModelHolder.get_model(MODEL_DIR, dtype)
    mel = log_mel_spectrogram(audio, n_mels=model.dims.n_mels, padding=N_SAMPLES)
    return model.detect_language(pad_or_trim(mel, N_FRAMES, axis=-2).astype(dtype))[1]


def transcribe_block(audio, duration, language, vad=None):
    started = time.monotonic()
    multilingual = language == "auto"
    if multilingual:
        language = choose_language(language_probabilities(audio), duration)
    if vad:
        chunks = speech_chunks(audio)
        result = decode_speech(audio, language, chunks)
    else:
        result = decode(audio, language)
    reply = normalize_result(result, time.monotonic() - started, duration, nested_words=vad is not None)
    if vad is not None:
        reply["decoder"] = {"name": reply["decoder"], "vad_filter": vad,
                            "word_timestamps": True, "condition_on_previous_text": False}
    if vad:
        reply["vad_no_speech"] = not chunks
    if multilingual:
        reply["multilingual"] = True
    return reply


def load_runtime() -> None:
    if not MODEL_DIR or not os.path.isdir(MODEL_DIR):
        raise RuntimeError("Lokales Whisper-Modellverzeichnis fehlt: %s" % MODEL_DIR)

    import importlib.metadata
    import mlx.core as mx
    import mlx_whisper
    from mlx_whisper.transcribe import ModelHolder

    if not mx.metal.is_available():
        raise RuntimeError("MLX meldet Metal als nicht verfügbar; kein CPU-Fallback")

    # Populate mlx-whisper's own process-wide model holder. Subsequent
    # transcriptions reuse these weights instead of loading them again.
    model = ModelHolder.get_model(MODEL_DIR, mx.float16)
    mx.eval(model.parameters())
    RUNTIME["actual_model"] = whisper_architecture(model)
    blocks = getattr(getattr(model, "decoder", None), "blocks", ())
    query = getattr(getattr(blocks[0], "attn", None), "query", None) if blocks else None
    bits = getattr(query, "bits", None)
    RUNTIME["precision"] = "int%d/fp16" % bits if isinstance(bits,int) else "fp16"
    RUNTIME.update(
        {
            "mx": mx,
            "mlx_whisper": mlx_whisper,
            "mlx_version": importlib.metadata.version("mlx"),
            "mlx_whisper_version": importlib.metadata.version("mlx-whisper"),
            "metal_device": mx.metal.device_info(),
        }
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "KienzledokuMLXASR/1.0"

    def log_message(self, fmt, *args):
        # Only technical request metadata. Never log audio or transcripts.
        print("%s - %s" % (self.address_string(), fmt % args), flush=True)

    def send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/health":
            mx = RUNTIME["mx"]
            self.send_json(
                200,
                {
                    "ok": True,
                    "model": MODEL_ID,
                    "device": "metal",
                    "resident": True,
                    "actual_model": RUNTIME["actual_model"], "backend": "mlx-whisper",
                    "backend_version": RUNTIME["mlx_whisper_version"], "precision": RUNTIME["precision"],
                    "allocator_bytes": int(mx.metal.get_active_memory()), "pid": os.getpid(),
                    "mlx": RUNTIME["mlx_version"],
                    "mlx_whisper": RUNTIME["mlx_whisper_version"],
                    "metal": RUNTIME["metal_device"],
                    "active_memory_mb": round(mx.metal.get_active_memory() / 1024 / 1024, 1),
                },
            )
        elif path == "/v1/models":
            self.send_json(
                200,
                {"object": "list", "data": [{"id": MODEL_ID, "object": "model"}]},
            )
        else:
            self.send_json(404, {"error": "not_found"})

    def do_POST(self):
        if urlsplit(self.path).path != "/v1/asr/final-block":
            self.send_json(404, {"error": "not_found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BYTES:
            self.send_json(413, {"error": "invalid_content_length"})
            return

        try:
            wav_bytes, language, vad = parse_multipart(
                self.headers.get("Content-Type", ""), self.rfile.read(length)
            )
            audio, duration = pcm16_mono_16k(wav_bytes)
            # MLX streams are thread-local. load_runtime() and inference must
            # therefore stay on the same server thread. Kienzledoku already
            # queues Final-ASR blocks serially, so a single HTTPServer is the
            # correct execution model for one resident Whisper instance.
            self.send_json(200, transcribe_block(audio, duration, language, vad))
        except InvalidVadOption as exc:
            self.send_json(422, {"error": "invalid_request", "detail": str(exc)})
        except ValueError as exc:
            self.send_json(400, {"error": "invalid_request", "detail": str(exc)})
        except Exception:
            # Backend exceptions may contain decoded fragments or model paths.
            self.send_json(500, {"error": "asr_failed", "detail": "Technischer ASR-Fehler"})


def self_test() -> None:
    boundary = "----test-boundary"
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\0\0" * 1600)
    body = (
        ("--%s\r\n" % boundary).encode()
        + b'Content-Disposition: form-data; name="file"; filename="test.wav"\r\n'
        + b"Content-Type: audio/wav\r\n\r\n"
        + wav_buffer.getvalue()
        + ("\r\n--%s\r\n" % boundary).encode()
        + b'Content-Disposition: form-data; name="language"\r\n\r\nde\r\n'
        + ("--%s--\r\n" % boundary).encode()
    )
    audio_bytes, language, vad = parse_multipart(
        "multipart/form-data; boundary=%s" % boundary, body
    )
    assert language == "de" and vad is None
    _, duration = validate_pcm16_mono_16k(audio_bytes)
    assert abs(duration - 0.1) < 1e-9
    normalized = normalize_result(
        {"text": "Test", "language": "de", "segments": []}, 0.05, duration
    )
    assert normalized["decoder"] in ("mlx-whisper-large-v3", "mlx-whisper-turbo-8bit")
    json.dumps(normalized)
    print("ASR-Selbsttest erfolgreich.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    load_runtime()
    print(
        "Whisper large-v3 resident | MLX/Metal | %s:%d | Modell=%s"
        % (HOST, PORT, MODEL_DIR),
        flush=True,
    )
    HTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
