import json
import math


def _format_timestamp(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def _format_timestamp_srt(seconds: float) -> str:
    ts = _format_timestamp(seconds)
    return ts.replace(".", ",")


def write_txt(path: str, result: dict):
    with open(path, "w", encoding="utf-8") as f:
        f.write(result["text"].strip())


def write_json(path: str, result: dict):
    out = {
        "text": result["text"].strip(),
        "language": result.get("language", ""),
        "segments": [
            {
                "start": s["start"],
                "end": s["end"],
                "text": s["text"].strip(),
                "confidence": round(s.get("avg_logprob", 0), 4),
            }
            for s in result.get("segments", [])
        ],
        "duration": round(result["segments"][-1]["end"], 2) if result.get("segments") else 0,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


def write_srt(path: str, result: dict):
    with open(path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(result.get("segments", []), start=1):
            f.write(f"{i}\n")
            f.write(f"{_format_timestamp_srt(seg['start'])} --> {_format_timestamp_srt(seg['end'])}\n")
            f.write(f"{seg['text'].strip()}\n\n")


def write_vtt(path: str, result: dict):
    with open(path, "w", encoding="utf-8") as f:
        f.write("WEBVTT\n\n")
        for seg in result.get("segments", []):
            f.write(f"{_format_timestamp(seg['start'])} --> {_format_timestamp(seg['end'])}\n")
            f.write(f"{seg['text'].strip()}\n\n")


def write_output(path: str, result: dict, fmt: str):
    writers = {
        "txt": write_txt,
        "json": write_json,
        "srt": write_srt,
        "vtt": write_vtt,
    }
    writer = writers.get(fmt)
    if writer is None:
        raise ValueError(f"Unsupported output format: {fmt}")
    writer(path, result)
