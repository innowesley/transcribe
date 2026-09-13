# Plan: Improve CLI Help Text for Pseudo-Subcommands

## Problem

The `--help` output doesn't document what `models`, `add-model`, and `batch` do. They're only mentioned briefly in the positional arg help line (`"File(s) to transcribe, or 'models' / 'batch <dir>'"`) and `add-model` isn't even mentioned there. The epilog has examples but no descriptions.

## Current Help Output

```
positional arguments:
  files                 File(s) to transcribe, or 'models' / 'batch <dir>'
```

Missing: `add-model` not mentioned, no description of what each does.

## Proposed Changes

**Single file:** `__main__.py`

### 1. Update positional arg help text (line 346-347)

Change from:
```python
parser.add_argument("files", nargs="*",
    help="File(s) to transcribe, or 'models' / 'batch <dir>'")
```
To:
```python
parser.add_argument("files", nargs="*",
    help="File(s) to transcribe, or use: 'models', 'add-model [name]', 'batch <dir>'")
```

### 2. Expand the epilog with a subcommands section (lines 318-338)

Add a "SUBCOMMANDS" section before the "examples:" section describing each pseudo-subcommand's purpose, arguments, and flags:

```
subcommands:
  models                List all cached Whisper models with sizes
  add-model [name]      Download a model (no name = list available models)
                        Models: tiny, small, base, medium, large-v1/v2/v3, turbo, etc.
  batch <dir>           Transcribe all media files in a directory
                        Use -g to filter, -f to force re-transcribe

examples:
  ...
```

### 3. No structural changes

Keep the pseudo-subcommand pattern as-is. It works well, and converting to proper argparse subparsers would be a larger refactor that could break the current flexible flag mixing.

## Files Modified

- `__main__.py` — 2 edits (positional help string + epilog text)

## Testing

Run `transcribe --help` and verify:
- Positional arg help mentions all 3 subcommands
- Epilog has a "subcommands:" section with descriptions
- Examples still render correctly
- All existing functionality unchanged
