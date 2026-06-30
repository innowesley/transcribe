import argparse
import fnmatch
import sys
from pathlib import Path

from .lib import engine
from .lib import formats

SUPPORTED_EXTS = {".mp3", ".wav", ".m4a", ".mp4", ".avi", ".mkv", ".mov", ".webm", ".flac", ".ogg", ".aac"}


def _model_help() -> str:
    avail = engine.available_models()
    parts = ", ".join(avail)
    sizes = engine.list_models()
    size_info = " ".join(f"{m['name']}({m['size_mb']:.0f}MB)" for m in sizes)
    return f"Model to use (default: turbo). Cached: {size_info or 'none'}"


def print_models():
    models = engine.list_models()
    if not models:
        print("No cached Whisper models found in ~/.cache/whisper/", file=sys.stderr)
        return
    print(f"{'Model':<20} {'Size':<10} Path")
    print("-" * 80)
    for m in models:
        print(f"{m['name']:<20} {m['size_mb']:<10.1f}MB  {m['path']}")
    print(file=sys.stderr)
    print(f"Total: {len(models)} models cached", file=sys.stderr)


def cmd_transcribe(args):
    src = Path(args.cmd)
    if not src.exists():
        print(f"Error: file not found: {src}", file=sys.stderr)
        sys.exit(1)
    if src.suffix.lower() not in SUPPORTED_EXTS:
        exts = ", ".join(sorted(SUPPORTED_EXTS))
        print(f"Warning: '{src.suffix}' may not be supported. Try: {exts}", file=sys.stderr)

    if args.list_models:
        print_models()
        return

    result = engine.transcribe_file(
        str(src),
        model_name=args.model,
        language=args.language,
        verbose=args.verbose,
    )

    stem = src.with_suffix("")
    out_path = stem.with_suffix(f".{args.output}")
    formats.write_output(str(out_path), result, args.output)
    print(f"Saved: {out_path}", file=sys.stderr)


def cmd_batch(args):
    src_dir = Path(args.directory)
    if not src_dir.is_dir():
        print(f"Error: not a directory: {src_dir}", file=sys.stderr)
        sys.exit(1)

    if args.list_models:
        print_models()
        return

    files = sorted(f for f in src_dir.iterdir() if f.suffix.lower() in SUPPORTED_EXTS)
    if args.glob:
        files = [f for f in files if fnmatch.fnmatch(f.name, args.glob)]
    if not files:
        label = f" (glob: {args.glob})" if args.glob else ""
        print(f"No media files found in {src_dir}{label}", file=sys.stderr)
        return

    print(f"Found {len(files)} media files in {src_dir}\n", file=sys.stderr)
    for i, f in enumerate(files, start=1):
        out_path = f.with_suffix(f".{args.output}")
        if out_path.exists() and not args.force:
            print(f"[{i}/{len(files)}] Skipping (exists): {f.name}", file=sys.stderr)
            continue
        print(f"[{i}/{len(files)}] Processing: {f.name}", file=sys.stderr)
        try:
            result = engine.transcribe_file(
                str(f),
                model_name=args.model,
                language=args.language,
                verbose=args.verbose,
            )
            formats.write_output(str(out_path), result, args.output)
            print(f"  -> Saved: {out_path.name}", file=sys.stderr)
        except Exception as e:
            print(f"  -> ERROR: {e}", file=sys.stderr)


def main():
    epilog = """examples:
  py -m transcribe audio.mp3
  py -m transcribe video.mp4 -m medium -o srt
  py -m transcribe lecture.m4a -l en
  py -m transcribe -L
  py -m transcribe models
  py -m transcribe batch ./podcasts/ -m turbo -o txt
  py -m transcribe batch ./videos/ -f
  py -m transcribe batch ./downloads/ -g "GMT*"
  py -m transcribe batch ./downloads/ -g "*.mp4"
"""

    parser = argparse.ArgumentParser(
        prog="transcribe",
        description="Convert audio/video to text using OpenAI Whisper",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("cmd", nargs="?",
        help="File to transcribe, or 'models' / 'batch'")
    parser.add_argument("directory", nargs="?",
        help="Directory of media files (when cmd='batch')")
    parser.add_argument("-g", "--glob", default=None,
        help="Glob pattern to filter files (batch only), e.g. 'GMT*', '*.mp4'")
    parser.add_argument("-m", "--model", default="turbo",
        help=_model_help())
    parser.add_argument("-o", "--output", default="txt",
        choices=["txt", "json", "srt", "vtt"],
        help="Output format (default: txt)")
    parser.add_argument("-l", "--language", default=None,
        help="Language code, e.g. en, sw (auto-detect if omitted)")
    parser.add_argument("-v", "--verbose", action="store_true",
        help="Show progress")
    parser.add_argument("-L", "--list-models", action="store_true",
        help="List cached models and exit")
    parser.add_argument("-f", "--force", action="store_true",
        help="Re-transcribe even if output exists (batch only)")

    args = parser.parse_args()

    try:
        if args.model:
            args.model = engine.resolve_model(args.model)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.cmd == "models":
        print_models()
    elif args.cmd == "batch":
        if not args.directory:
            parser.error("batch requires a directory path")
        if args.list_models:
            print_models()
        else:
            cmd_batch(args)
    elif args.cmd:
        cmd_transcribe(args)
    elif args.list_models:
        print_models()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
