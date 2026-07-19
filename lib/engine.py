import sys
import warnings
from pathlib import Path

_CACHE_DIR = Path.home() / ".cache" / "whisper"
_MODEL_CACHE = {}

ALIASES = {
    "turbo": "large-v3-turbo",
}


def _whisper_models() -> dict[str, str]:
    import whisper
    return dict(whisper._MODELS)


def available_downloads() -> list[str]:
    return sorted(_whisper_models().keys())


def list_models() -> list[dict]:
    if not _CACHE_DIR.exists():
        return []
    result = []
    for pt in sorted(_CACHE_DIR.glob("*.pt")):
        file_stem = pt.stem
        aliases = [k for k, v in ALIASES.items() if v == file_stem]
        result.append({
            "name": file_stem,
            "aliases": aliases,
            "file": pt.name,
            "size_mb": round(pt.stat().st_size / (1024 * 1024), 1),
            "path": str(pt),
        })
    return result


def download_model(name: str) -> None:
    resolved = ALIASES.get(name, name)
    cached = _CACHE_DIR / f"{resolved}.pt"
    if cached.exists():
        return
    import whisper
    print(f"Downloading model '{resolved}'...", file=sys.stderr)
    try:
        whisper.load_model(resolved, download_root=str(_CACHE_DIR))
        print(f"Done. Model cached at {_CACHE_DIR}", file=sys.stderr)
    except Exception as e:
        print(f"Error downloading model '{resolved}': {e}", file=sys.stderr)
        sys.exit(1)


def resolve_model(name: str) -> str:
    resolved = ALIASES.get(name, name)
    if (_CACHE_DIR / f"{resolved}.pt").exists():
        return resolved
    if resolved in _whisper_models():
        return resolved
    cached = sorted(pt.stem for pt in _CACHE_DIR.glob("*.pt"))
    avail = available_downloads()
    msg = f"Unknown model '{name}'."
    if cached:
        msg += f" Cached: {', '.join(cached)}"
    if avail:
        msg += f" Available: {', '.join(avail)}"
    raise ValueError(msg)


def load_model(name: str = "base"):
    resolved = resolve_model(name)
    if resolved not in _MODEL_CACHE:
        cached = _CACHE_DIR / f"{resolved}.pt"
        if not cached.exists():
            raise FileNotFoundError(
                f"Model '{resolved}' not cached at {cached}. "
                f"Use 'py -m transcribe add-model {resolved}' to download it."
            )
        import whisper
        warnings.filterwarnings("ignore")
        _MODEL_CACHE[resolved] = whisper.load_model(resolved)
    return _MODEL_CACHE[resolved]


def transcribe_file(path: str, model_name: str = "base", language: str | None = None, verbose: bool = False) -> dict:
    model = load_model(model_name)
    opts = {"verbose": verbose}
    if language:
        opts["language"] = language
    result = model.transcribe(path, **opts)
    return result
