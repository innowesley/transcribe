# Plan: Full Audit & Fix — transcribe CLI

## Status: Ready for execution

All 4 tiers to be implemented in order.

---

## Execution Order

### Step 1: Tier 1 — High-Priority Bugs

#### 1a. Fix cancelling download prompt triggering download
**File: `__main__.py:143-153`**

Current (buggy):
```python
if result == "download" or result is None:
    engine.download_model(args.model)
    return True
elif result == "cancel":
    print("Cancelled.", file=sys.stderr)
    return False
else:
    args.model = result
    return True
```

Fix: Only download on explicit selection, cancel on None/Esc/Ctrl+C:
```python
if result == "download":
    engine.download_model(args.model)
    return True
elif result == "cancel" or result is None:
    print("Cancelled.", file=sys.stderr)
    return False
else:
    args.model = result
    return True
```

Also narrow the exception catch at line 148 from `except Exception` to `except (KeyboardInterrupt, Exception)` or remove entirely (questionary handles its own signals).

#### 1b. Fix `--limit 0` issues
**File: `__main__.py` (multiple locations)**

1. Add validation after line 370 (after `args = parser.parse_args()`):
```python
if args.limit is not None and args.limit <= 0:
    parser.error("--limit must be greater than 0")
```

2. Fix temp file cleanup at line 198: change `if args.limit and src_path.exists()` to `if args.limit is not None and src_path.exists()`

3. Fix display at line 255: change `f"Limit: {args.limit or 'full'} min"` to `f"Limit: {args.limit} min" if args.limit is not None else "Limit: full min"`

4. Fix cleanup at line 286: change `if args.limit and src != Path(args.files[0]) and src.exists()` to `if args.limit is not None and src != Path(args.files[0]) and src.exists()`

---

### Step 2: Tier 2 — Medium-Priority Fixes

#### 2a. Add `--version` flag
**File: `__main__.py`**

Add after line 368 (after the `-y` argument):
```python
try:
    from importlib.metadata import version as pkg_version
    _version = pkg_version("transcribe")
except Exception:
    _version = "dev"
parser.add_argument("--version", action="version", version=f"%(prog)s {_version}")
```

#### 2b. Fix `batch dir --test` confusing error
**File: `__main__.py:405-426`**

Reorder the dispatch: check `first == "batch"` and `first == "models"` and `first == "add-model"` **before** checking `args.test`. Or add a clear error when `--test` is combined with batch:

```python
if args.test:
    if first == "batch" and not Path(first).exists():
        parser.error("--test is not compatible with batch mode")
    src = Path(raw[0])
    ...
```

#### 2c. Add confirmation prompt to `cmd_add_model`
**File: `__main__.py:290-314`**

Before `engine.download_model(model_name)` at line 314, add:
```python
if not args.yes:
    confirm = questionary.confirm(f"Download '{model_name}'?").ask()
    if not confirm:
        print("Cancelled.", file=sys.stderr)
        return
```

#### 2d. Add `"avg_logprob"` field alongside `"confidence"` in JSON output
**File: `formats.py:28-33`**

Keep `"confidence"` for backward compatibility, add `"avg_logprob"` as the accurate label:
```python
{
    "start": s["start"],
    "end": s["end"],
    "text": s["text"].strip(),
    "confidence": round(s.get("avg_logprob", 0), 4),  # deprecated: actually avg_logprob
    "avg_logprob": round(s.get("avg_logprob", 0), 4),
}
```

#### 2e. Fix predictable temp path
**File: `__main__.py:80`**

Change:
```python
trimmed = Path("/tmp") / f"trim_{src.stem}{src.suffix}"
```
To:
```python
import tempfile
_tmp = tempfile.NamedTemporaryFile(suffix=src.suffix, prefix="trim_", delete=False)
_tmp.close()
trimmed = Path(_tmp.name)
```

This creates the file atomically (no TOCTOU race) and returns a unique path. The file is then overwritten by ffmpeg with `-y`.

#### 2f. Print message when model is changed in batch
**File: `__main__.py:158`**

After `args.model = result`, add:
```python
print(f"Switching to model '{result}' for remaining files.", file=sys.stderr)
```

#### 2g. Replace `sys.exit()` in engine.py with exceptions
**File: `engine.py:50-51` + `__main__.py` (4 call sites)**

In `engine.py`, change:
```python
except Exception as e:
    print(f"Error downloading model '{resolved}': {e}", file=sys.stderr)
    sys.exit(1)
```
To:
```python
except Exception as e:
    raise RuntimeError(f"Error downloading model '{resolved}': {e}") from e
```

In `__main__.py`, wrap ALL 4 call sites of `engine.download_model()` with try/except:

1. **`_ensure_model` line 117** (`--yes` path):
```python
if args.yes:
    try:
        engine.download_model(args.model)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return False
    return True
```

2. **`_ensure_model` line 123** (no cached models path):
```python
if not cached:
    try:
        engine.download_model(args.model)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return False
    return True
```

3. **`_ensure_model` line 152** (user selects "download" from prompt):
```python
if result == "download":
    try:
        engine.download_model(args.model)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        return False
    return True
```

4. **`cmd_add_model` line 314:**
```python
try:
    engine.download_model(model_name)
except RuntimeError as e:
    print(f"Error: {e}", file=sys.stderr)
    sys.exit(1)
```

---

### Step 3: Tier 3 — Low-Priority Improvements

#### 3a. Fix Windows-specific `py` in error message
**File: `engine.py:77`**

Change `"Use 'py -m transcribe add-model {resolved}'"` to `"Use 'transcribe add-model {resolved}'"`.

#### 3b. Warn when `--glob` used outside batch mode
**File: `__main__.py` (after `raw = args.files`)**

Add after line 382 (`raw = args.files`) and before dispatch:
```python
if args.glob and (not raw or raw[0] != "batch" or Path("batch").exists()):
    print("Warning: --glob is only used with batch mode", file=sys.stderr)
```

#### 3c. Show count of skipped non-media files in batch
**File: `__main__.py:214`**

Change:
```python
files = sorted(f for f in src_dir.iterdir() if f.suffix.lower() in SUPPORTED_EXTS)
```
To:
```python
all_files = sorted(src_dir.iterdir())
files = [f for f in all_files if f.suffix.lower() in SUPPORTED_EXTS]
skipped = len(all_files) - len(files)
```

Then after line 222 (`print(f"Found {len(files)} media files...")`), add:
```python
if skipped:
    print(f"Skipped {skipped} non-media files", file=sys.stderr)
```

#### 3e. Handle empty model list in `--test`
**File: `__main__.py:250`**

After `all_models = engine.list_models()`, add:
```python
if not all_models:
    print("No cached models found. Use 'transcribe add-model' to download.", file=sys.stderr)
    return
```

#### 3f. Multi-format output (optional, skip if too complex)

Leave as-is for now. The current behavior (default all 4, `-o` for single) is clear enough. Adding `nargs="+"` to `-o` would be a larger change.

---

### Step 4: Tier 4 — Documentation

#### 4a. Update `--help` epilog
**File: `__main__.py:318-338`**

Replace the epilog with an expanded version that includes a SUBCOMMANDS section:

```python
epilog = """subcommands:
  models                List all cached Whisper models with sizes
  add-model [name]      Download a model (no name = list available models)
                        Models: tiny, small, base, medium, large-v1/v2/v3, turbo
  batch <dir>           Transcribe all media files in a directory
                        Use -g to filter, -f to force re-transcribe

examples:
  ...existing examples...
"""
```

#### 4b. Update positional arg help text
**File: `__main__.py:346-347`**

Change:
```python
help="File(s) to transcribe, or 'models' / 'batch <dir>'"
```
To:
```python
help="File(s) to transcribe, or use: 'models', 'add-model [name]', 'batch <dir>'"
```

#### 4c. Update `-l` help text
**File: `__main__.py:355-356`**

Change:
```python
help="Language code, e.g. en, sw (auto-detect if omitted)"
```
To:
```python
help="Language code or name, e.g. en, sw, english, swahili (auto-detect if omitted)"
```

#### 4d. Update `-t` help text
**File: `__main__.py:357-358`**

Change:
```python
help="Transcribe only first N minutes (e.g. --limit 2)"
```
To:
```python
help="Transcribe first N minutes, e.g. --limit 2 or --limit 0.5 for 30s"
```

#### 4e. Update README.md
**File: `README.md`**

Expand from 4 examples to comprehensive sections:
- Usage (single file, multiple files, shell glob)
- Model Management (models, add-model, model selection)
- Batch Mode (batch, glob filter, force re-transcribe)
- Output (formats, naming convention `name.model.fmt`, skip-existing)
- Options (language aliases, limit, test mode, quiet, overwrite)
- Interrupt behavior (partial save)
- Version, License

---

## Files Modified

| File | Changes |
|---|---|
| `__main__.py` | Steps 1a, 1b, 2a, 2b, 2c, 2e, 2f, 2g, 3b, 3c, 3d, 4a, 4b, 4c, 4d |
| `lib/engine.py` | Steps 2g, 3a |
| `lib/formats.py` | Step 2d |
| `README.md` | Step 4e |

## Verification

After all changes:
1. `transcribe --help` — verify subcommands section, language aliases, limit fractions
2. `transcribe --version` — verify version output
3. `transcribe models` — verify listing
4. `transcribe add-model tiny --yes` — verify auto-download
5. `transcribe add-model tiny` — verify confirmation prompt appears
6. `transcribe nonexistent.mp3` — verify error
7. `transcribe some.mp3 --limit 0` — verify validation error
8. `transcribe batch ./dir --test` — verify clear error
9. `transcribe some.mp3 -g "*.mp4"` — verify warning
10. `cat output.json | python -m json.tool` — verify both `confidence` and `avg_logprob` fields
