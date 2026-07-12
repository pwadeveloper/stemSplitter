# Stem Splitter

FastAPI service that accepts an `.mp3`/`.wav` upload, runs Meta's HTDemucs on it, and returns local paths to the four separated stems (vocals, drums, bass, other).

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then add your GEMINI_API_KEY
```

## Run

Backend (port 8000):

```bash
uvicorn main:app --reload
```

Web client (port 3000 — proxies `/api/*` to the backend, no CORS needed):

```bash
cd client && npm run dev
```

Then open http://localhost:3000: drop an `.mp3`/`.wav` on the page to get four
stem players plus a Gemini lyric transcription and theme summary.

## Usage

```bash
curl -X POST http://127.0.0.1:8000/separate \
  -F "file=@/path/to/song.mp3"
```

Response:

```json
{
  "uploaded_file": "temp_uploads/<uuid>_song.mp3",
  "stems": {
    "vocals": "stems/htdemucs/<uuid>_song/vocals.wav",
    "drums": "stems/htdemucs/<uuid>_song/drums.wav",
    "bass": "stems/htdemucs/<uuid>_song/bass.wav",
    "other": "stems/htdemucs/<uuid>_song/other.wav"
  }
}
```

### Analyze vocals with Gemini

Pass the `vocals` path returned by `/separate`:

```bash
curl -X POST http://127.0.0.1:8000/analyze-vocals \
  -H "Content-Type: application/json" \
  -d '{"vocals_path": "stems/htdemucs/<uuid>_song/vocals.wav"}'
```

Response:

```json
{
  "vocals_path": "stems/htdemucs/<uuid>_song/vocals.wav",
  "analysis": "<lyric transcription and one-paragraph theme summary>"
}
```

The vocal stem is uploaded via the Gemini File API, analyzed with `gemini-2.5-flash`, and deleted from the API afterwards. Only paths inside `stems/` are accepted. Requires `GEMINI_API_KEY` in `.env`.

Notes:
- Uploads are saved to `temp_uploads/`; Demucs output goes to `stems/`.
- The first request downloads the HTDemucs model weights (~300 MB), so it will be slow once.
- The endpoint blocks until separation finishes (typically ~1× track length on CPU).
