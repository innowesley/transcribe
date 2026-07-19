import argparse
import fnmatch
import glob as glob_module
import io
import subprocess
import sys
import time
from pathlib import Path

import questionary

from .lib import engine
from .lib import formats

SUPPORTED_EXTS = {".mp3", ".wav", ".m4a", ".mp4", ".avi", ".mkv", ".mov", ".webm", ".flac", ".ogg", ".aac"}

LANGUAGE_ALIASES = {
    "english": "en", "swahili": "sw", "french": "fr", "spanish": "es",
    "chinese": "zh", "japanese": "ja", "korean": "ko", "arabic": "ar",
    "portuguese": "pt", "german": "de", "italian": "it", "russian": "ru",
    "hindi": "hi", "dutch": "nl", "polish": "pl", "turkish": "tr",
    "vietnamese": "vi", "thai": "th", "indonesian": "id", "malay": "ms",
}


ALL_FORMATS = ["txt", "json", "srt", "vtt"]


def _out_path(src: Path, model: str, fmt: str) -> Path:
    return src.with_suffix(f".{model}.{fmt}")


def _partial_path(src: Path, model: str) -> Path:
    return src.with_suffix(f".{model}.partial.txt")


class TeeCapture:
    def __init__(self):
        self.buf = io.StringIO()
        self.terminal = sys.stdout

    def write(self, text):
        self.terminal.write(text)
        self.buf.write(text)

    def flush(self):
        self.terminal.flush()

    def getvalue(self):
        return self.buf.getvalue()


def _model_help() -> str:
    sizes = engine.list_models()
    size_info = " ".join(f"{m['name']}({m['size_mb']:.0f}MB)" for m in sizes)
    if not size_info:
        return "Model (default: base). None cached — use 'add-model' to download."
    return f"Model to use (default: base). Cached: {size_info}. Use 'add-model' to download more."


def print_models():
    models = engine.list_models()
    if not models:
        print("No cached Whisper models found in ~/.cache/whisper/", file=sys.stderr)
        return
    print(f"{'CLI name(s)':<35} {'Size':<10} File")
    print("-" * 85)
    for m in models:
        names = m["name"]
        if m["aliases"]:
            names += "  |  " + " | ".join(m["aliases"])
        print(f"{names:<35} {m['size_mb']:<10.1f}MB  {m['file']}")
    print(file=sys.stderr)
    print(f"Total: {len(models)} models cached  |  Default: base", file=sys.stderr)


def _maybe_trim(src: Path, limit_minutes: float | None) -> Path:
    if limit_minutes is None:
        return src
    trimmed = Path("/tmp") / f"trim_{src.stem}{src.suffix}"
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src),
             "-t", str(limit_minutes * 60),
             "-c", "copy", str(trimmed)],
            check=True, capture_output=True,
        )
    except FileNotFoundError:
        print("Error: ffmpeg not found. Install ffmpeg to use --limit.",
              file=sys.stderr)
        sys.exit(1)
    except subprocess.CalledProcessError as e:
        err = e.stderr.decode("utf-8", errors="replace") if e.stderr else str(e)
        print(f"Error: ffmpeg failed: {err}", file=sys.stderr)
        sys.exit(1)
    print(f"Trimmed to {limit_minutes} min: {trimmed.name}", file=sys.stderr)
    return trimmed


def _save_partial(capture: TeeCapture | None, src: Path, model: str):
    if capture is None:
        return
    text = capture.getvalue().strip()
    if not text:
        return
    partial = _partial_path(src, model)
    partial.write_text(text)
    print(f"\nInterrupted. Partial saved: {partial}", file=sys.stderr)


def _ensure_model(args) -> bool:
    model_path = engine._CACHE_DIR / f"{args.model}.pt"
    if model_path.exists():
        return True

    if args.yes:
        engine.download_model(args.model)
        return True

    cached = engine.list_models()
    if not cached:
        engine.download_model(args.model)
        return True

    choices = [
        questionary.Choice(
            title=f"Download '{args.model}'",
            value="download",
        ),
    ]
    for m in cached:
        label = m["name"]
        if m["aliases"]:
            label += f"  [alias: {' | '.join(m['aliases'])}]"
        choices.append(
            questionary.Choice(
                title=f"Use cached '{label}' ({m['size_mb']:.0f}MB)",
                value=m["name"],
            )
        )
    choices.append(questionary.Choice(title="Cancel", value="cancel"))

    try:
        result = questionary.select(
            f"Model '{args.model}' not cached. What would you like to do?",
            choices=choices,
        ).ask()
    except Exception:
        result = None

    if result == "download" or result is None:
        engine.download_model(args.model)
        return True
    elif result == "cancel":
        print("Cancelled.", file=sys.stderr)
        return False
    else:
        args.model = result
        return True


def transcribe_one(src: Path, args):
    if not src.exists():
        print(f"Error: file not found: {src}", file=sys.stderr)
        return
    if src.suffix.lower() not in SUPPORTED_EXTS:
        exts = ", ".join(sorted(SUPPORTED_EXTS))
        print(f"Warning: '{src.suffix}' may not be supported. Try: {exts}", file=sys.stderr)

    if not _ensure_model(args):
        return False

    fmts = [args.output] if args.output else ALL_FORMATS
    all_exist = all(_out_path(src, args.model, f).exists() for f in fmts)
    if all_exist and not args.force:
        print(f"Skipping {src.name} → {args.model}: outputs exist", file=sys.stderr)
        return True

    src_path = _maybe_trim(src, args.limit)
    verbose = not args.quiet
    capture = TeeCapture() if verbose else None

    try:
        if capture:
            sys.stdout = capture
        result = engine.transcribe_file(
            str(src_path),
            model_name=args.model,
            language=args.language,
            verbose=verbose,
        )
    except KeyboardInterrupt:
        _save_partial(capture, src, args.model)
        return False
    finally:
        if capture:
            sys.stdout = capture.terminal
        if args.limit and src_path.exists():
            src_path.unlink()

    for fmt in fmts:
        out_path = _out_path(src, args.model, fmt)
        formats.write_output(str(out_path), result, fmt)
        print(f"Saved: {out_path}", file=sys.stderr)
    return True


def cmd_batch(args):
    src_dir = Path(args.directory)
    if not src_dir.is_dir():
        print(f"Error: not a directory: {src_dir}", file=sys.stderr)
        sys.exit(1)

    files = sorted(f for f in src_dir.iterdir() if f.suffix.lower() in SUPPORTED_EXTS)
    if args.glob:
        files = [f for f in files if fnmatch.fnmatch(f.name, args.glob)]
    if not files:
        label = f" (glob: {args.glob})" if args.glob else ""
        print(f"No media files found in {src_dir}{label}", file=sys.stderr)
        return

    print(f"Found {len(files)} media files in {src_dir}\n", file=sys.stderr)
    for i, f in enumerate(files, start=1):
        print(f"[{i}/{len(files)}] Processing: {f.name}", file=sys.stderr)
        ok = transcribe_one(f, args)
        if ok is False:
            print(f"\nInterrupted at file {i}/{len(files)}.", file=sys.stderr)
            sys.exit(130)


def cmd_multi(file_list: list[str], args):
    files = [f for f in file_list if Path(f).suffix.lower() in SUPPORTED_EXTS]
    skipped = len(file_list) - len(files)
    if skipped:
        print(f"Skipped {skipped} non-media file(s)", file=sys.stderr)
    if not files:
        print("No media files to process.", file=sys.stderr)
        return

    for i, f in enumerate(files, start=1):
        src = Path(f)
        if len(files) > 1:
            print(f"[{i}/{len(files)}] Processing: {src.name}", file=sys.stderr)
        ok = transcribe_one(src, args)
        if ok is False:
            print(f"\nInterrupted at file {i}/{len(files)}.", file=sys.stderr)
            sys.exit(130)


def cmd_test(src: Path, args):
    src = _maybe_trim(src, args.limit)
    all_models = engine.list_models()
    print(f"\n{' Testing all models on ' + src.name + ' ':=^70}", file=sys.stderr)
    lang = args.language or "auto"
    print(f"Language: {lang}  |  Limit: {args.limit or 'full'} min\n", file=sys.stderr)

    rows = []
    for i, m in enumerate(all_models, start=1):
        name = m["name"]
        print(f"── [{i}/{len(all_models)}] {name} {'─' * (50 - len(name))}", file=sys.stderr)
        t0 = time.monotonic()
        result = engine.transcribe_file(
            str(src),
            model_name=name,
            language=args.language,
            verbose=not args.quiet,
        )
        elapsed = time.monotonic() - t0
        segs = result.get("segments", [])
        duration = segs[-1]["end"] if segs else 0
        ratio = duration / elapsed if elapsed > 0 else 0
        print(file=sys.stderr)
        rows.append({"name": name, "elapsed": elapsed, "ratio": ratio, "size_mb": m["size_mb"]})

    print(f"{' Summary ':=^70}", file=sys.stderr)
    print(f"{'Model':<10} {'Time':<8} {'Speed':<12} {'Size':<10}", file=sys.stderr)
    print("-" * 70, file=sys.stderr)
    for r in rows:
        mins = int(r["elapsed"] // 60)
        secs = int(r["elapsed"] % 60)
        speed_str = f"{r['ratio']:.1f}x" if r["ratio"] > 0 else "?"
        print(f"{r['name']:<10} {mins}:{secs:02d}    {speed_str:<10} {r['size_mb']:<10.1f}MB", file=sys.stderr)
    print("-" * 70, file=sys.stderr)
    print("Done — no files saved (--test mode).", file=sys.stderr)

    if args.limit and src != Path(args.files[0]) and src.exists():
        src.unlink()


def cmd_add_model(model_name, args):
    cache_dir = engine._CACHE_DIR
    cached_stems = {pt.stem for pt in cache_dir.glob("*.pt")}
    downloadables = engine.available_downloads()

    def _show_available():
        for m in downloadables:
            tag = " [cached]" if m in cached_stems else ""
            print(f"  {m}{tag}", file=sys.stderr)

    if model_name is None:
        print("Available models:", file=sys.stderr)
        _show_available()
        return

    if model_name in cached_stems:
        print(f"Model '{model_name}' is already cached.", file=sys.stderr)
        return

    if model_name not in downloadables:
        print(f"Unknown model '{model_name}'. Available:", file=sys.stderr)
        _show_available()
        sys.exit(1)

    engine.download_model(model_name)


def main():
    epilog = """examples:
  py -m transcribe audio.mp3
  py -m transcribe video.mp4 -m medium -o srt
  py -m transcribe lecture.m4a -l en
  py -m transcribe lecture.m4a --limit 2       # first 2 minutes
  py -m transcribe long.m4a --limit 0.5         # first 30 seconds
  py -m transcribe file1.m4a file2.m4a          # multiple files
  py -m transcribe GMT*.m4a                     # shell glob
  py -m transcribe -L
  py -m transcribe models
  py -m transcribe sample.m4a --test             # compare all models
  py -m transcribe sample.m4a --test --limit 1   # test first 1 min
  py -m transcribe add-model large-v3            # download model
  py -m transcribe add-model turbo               # ensure model cached
  py -m transcribe batch ./podcasts/
  py -m transcribe batch ./videos/ -f            # force re-transcribe
  py -m transcribe batch ./downloads/ -g "GMT*"
  py -m transcribe file.mp3 -f                   # overwrite existing output
  py -m transcribe file.mp3 --overwrite          # same as -f
  py -m transcribe file.mp3 -o txt               # single format (skip all default)
"""

    parser = argparse.ArgumentParser(
        prog="transcribe",
        description="Convert audio/video to text using OpenAI Whisper",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="*",
        help="File(s) to transcribe, or 'models' / 'batch <dir>'")
    parser.add_argument("-g", "--glob", default=None,
        help="Glob pattern to filter files (batch only), e.g. 'GMT*', '*.mp4'")
    parser.add_argument("-m", "--model", default="base",
        help=_model_help())
    parser.add_argument("-o", "--output", default=None,
        choices=["txt", "json", "srt", "vtt"],
        help="Output format: txt, json, srt, vtt (default: all)")
    parser.add_argument("-l", "--language", "--lang", default=None,
        help="Language code, e.g. en, sw (auto-detect if omitted)")
    parser.add_argument("-t", "--limit", type=float, default=None,
        help="Transcribe only first N minutes (e.g. --limit 2)")
    parser.add_argument("-T", "--test", action="store_true",
        help="Test all models on file, show comparison (no files saved)")
    parser.add_argument("-q", "--quiet", action="store_true",
        help="Suppress progress bar")
    parser.add_argument("-L", "--list-models", action="store_true",
        help="List cached models and exit")
    parser.add_argument("-f", "--force", "--overwrite", action="store_true",
        help="Re-transcribe even if output exists")
    parser.add_argument("-y", "--yes", action="store_true",
        help="Auto-download model without prompt")

    args = parser.parse_args()

    try:
        if args.model:
            args.model = engine.resolve_model(args.model)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.language:
        args.language = LANGUAGE_ALIASES.get(args.language.lower(), args.language)

    raw = args.files

    if not raw:
        if args.list_models:
            print_models()
        else:
            parser.print_help()
        return

    expanded = []
    for f in raw:
        if any(c in f for c in "*?["):
            matches = sorted(glob_module.glob(f))
            if not matches:
                print(f"Warning: no files match '{f}'", file=sys.stderr)
            expanded.extend(matches)
        else:
            expanded.append(f)
    raw = expanded

    if not raw:
        return

    first = raw[0]

    if args.test:
        src = Path(raw[0])
        if not src.exists():
            print(f"Error: file not found: {src}", file=sys.stderr)
            sys.exit(1)
        if len(raw) > 1:
            print(f"Warning: --test uses first file only. Ignored: {raw[1:]}", file=sys.stderr)
        cmd_test(src, args)
    elif first == "models" and not Path(first).exists():
        print_models()
    elif first == "add-model" and not Path(first).exists():
        model_name = raw[1] if len(raw) >= 2 else None
        cmd_add_model(model_name, args)
    elif first == "batch" and not Path(first).exists():
        if len(raw) < 2:
            parser.error("batch requires a directory path")
        args.directory = raw[1]
        cmd_batch(args)
    else:
        cmd_multi(raw, args)


if __name__ == "__main__":
    main()
