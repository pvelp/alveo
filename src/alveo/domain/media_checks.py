"""Bounded container checks for local review. Do not execute codecs or external tools."""

import wave
from typing import BinaryIO


def _duration(stream: BinaryIO, size: int) -> float:
    offset = 0
    seconds = 0.0
    video = False
    payload = False
    for _ in range(1024):
        if offset == size:
            break
        stream.seek(offset)
        header = stream.read(8)
        length = int.from_bytes(header[:4], "big")
        kind = header[4:]
        if length == 1:
            length = int.from_bytes(stream.read(8), "big")
        if length == 0 and kind == b"mdat":
            length = size - offset
        body = length - (stream.tell() - offset)
        if body < 0 or offset + length > size:
            raise ValueError("Invalid movie box length.")
        if kind == b"mdat":
            payload = body > 0
        if kind == b"moov":
            if body > 8 * 1024 * 1024:
                raise ValueError("Movie metadata exceeds the inspection limit.")
            metadata = stream.read(body)
            video = b"vide" in metadata and b"trak" in metadata
            if metadata[4:8] != b"mvhd" or len(metadata) < 40 or metadata[8] > 1:
                raise ValueError("Missing supported movie header.")
            start = 28 if metadata[8] else 20
            scale = int.from_bytes(metadata[start : start + 4], "big")
            width = 8 if metadata[8] else 4
            if scale:
                seconds = int.from_bytes(metadata[start + 4 : start + 4 + width], "big") / scale
        offset += length
    if offset != size or not video or not payload or not seconds:
        raise ValueError("Require a timed video track and media data.")
    return seconds


def inspect(stream: BinaryIO, size: int, ext: str) -> dict[str, float]:
    stream.seek(0)
    if ext == ".mp4":
        return {"measured_seconds": _duration(stream, size)}
    if ext == ".wav":
        try:
            with wave.open(stream, "rb") as audio:
                frames = audio.getnframes()
                if not frames:
                    raise ValueError("Empty soundtrack.")
                audio.setpos(frames - 1)
                if len(audio.readframes(1)) != audio.getnchannels() * audio.getsampwidth():
                    raise ValueError("Truncated soundtrack.")
        except (wave.Error, EOFError) as exc:
            raise ValueError("Require a complete PCM soundtrack.") from exc
    if ext == ".png":
        if size < 57 or stream.read(16)[12:] != b"IHDR":
            raise ValueError("Missing PNG header.")
        stream.seek(-12, 2)
        if stream.read(8) != b"\x00\x00\x00\x00IEND":
            raise ValueError("Missing PNG end marker.")
    if ext in (".jpeg", ".jpg"):
        if size < 32:
            raise ValueError("Incomplete JPEG.")
        stream.seek(-2, 2)
        if stream.read(2) != b"\xff\xd9":
            raise ValueError("Missing JPEG end marker.")
    return {}
