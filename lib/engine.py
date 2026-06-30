import warnings
from pathlib import Path

_CACHE_DIR = Path.home() / ".cache" / "whisper"
_MODEL_CACHE = {}

WHISPER_CANONICAL = {
    "tiny": "tiny",
    "base": "base",
    "small": "small",
    "medium": "medium",
    "large": "large-v3",
    "large-v3": "large-v3",
    "turbo": "large-v3-turbo",
    "large-v3-turbo": "large-v3-turbo",
}


def _cached_models() -> dict[str, Path]:
    if not _CACHE_DIR.exists():
        return {}
    models = {}
    for pt in sorted(_CACHE_DIR.glob("*.pt")):
        name = pt.stem.replace("-", "_") if "-" in pt.stem else pt.stem
        models[name] = pt
    return models


def list_models() -> list[dict]:
    models = _cached_models()
    return [
        {"name": name, "size_mb": round(f.stat().st_size / (1024 * 1024), 1), "path": str(f)}
        for name, f in models.items()
    ]


def available_models() -> list[str]:
    cached_stems = {pt.stem for pt in _CACHE_DIR.glob("*.pt")}
    result = []
    for canonical, file_stem in WHISPER_CANONICAL.items():
        if file_stem in cached_stems:
            if canonical not in result:
                result.append(canonical)
    return result


def resolve_model(name: str) -> str:
    if name in WHISPER_CANONICAL:
        cached_stems = {pt.stem for pt in _CACHE_DIR.glob("*.pt")}
        file_stem = WHISPER_CANONICAL[name]
        if file_stem in cached_stems:
            return name
    for pt in _CACHE_DIR.glob("*.pt"):
        if pt.stem == name:
            for cn, fs in WHISPER_CANONICAL.items():
                if fs == pt.stem:
                    return cn
    avail = available_models()
    raise ValueError(
        f"Unknown model '{name}'. Choose from: {', '.join(avail)}"
    )


def load_model(name: str = "turbo"):
    canonical = resolve_model(name)
    if canonical not in _MODEL_CACHE:
        import whisper
        warnings.filterwarnings("ignore")
        _MODEL_CACHE[canonical] = whisper.load_model(canonical)
    return _MODEL_CACHE[canonical]


def transcribe_file(path: str, model_name: str = "turbo", language: str | None = None, verbose: bool = False) -> dict:
    model = load_model(model_name)
    opts = {"verbose": verbose}
    if language:
        opts["language"] = language
    result = model.transcribe(path, **opts)
    return result
