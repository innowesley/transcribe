# transcribe — Audio/Video Transcription

Transcribe audio and video files using OpenAI Whisper.

```bash
pip install git+https://github.com/innowesley/transcribe.git
```

## Usage

```bash
# Single file
transcribe audio.mp3

# Multiple files
transcribe a.mp3 b.mp3

# Specify model and format
transcribe audio.mp3 -m medium -o srt

# First 2 minutes only
transcribe audio.mp3 --limit 2
```

Or via `py -m`:
```bash
py -m transcribe audio.mp3
```

## License

MIT
