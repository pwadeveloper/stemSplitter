# Stem Splitter

Split a song into six stems — **vocals, drums, bass, guitar, piano, other** — using Meta's HTDemucs (`htdemucs_6s`), with a web dashboard, Gemini-powered song-key detection, one-click ZIP export, and a DaVinci Resolve integration that imports stems straight into your Media Pool.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then add your GEMINI_API_KEY (for song-key detection)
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

Open http://localhost:3000 and drop an `.mp3`/`.wav` on the page: you get six stem players, the song's key (detected by Gemini from the harmonic stem), and an "Export all" ZIP download.

Notes:
- Uploads are saved to `temp_uploads/`; Demucs output goes to `stems/<model>/<track>/`.
- The first separation downloads the `htdemucs_6s` model weights, so it is slow once.
- Separation runs on the CPU and takes roughly the length of the track.

## DaVinci Resolve integration

`resolve_stem_splitter.py` separates the first audio clip in the Media Pool's
active bin and imports the six stems into a new sub-bin — without leaving Resolve.

### Setup (one time)

1. Copy `resolve_stem_splitter.py` into Resolve's scripts folder:

   | OS | Path |
   |---|---|
   | macOS | `/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility/` |
   | Windows | `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Utility\` |
   | Linux | `/opt/resolve/Fusion/Scripts/Utility/` |

   (The per-user macOS equivalent under `~/Library/Application Support/...` also works.
   Using `Scripts/Comp` instead of `Scripts/Utility` lists it under the Comp submenu.)

2. Restart Resolve (or reopen the menu). The script appears under
   **Workspace → Scripts → Utility → resolve_stem_splitter**.

The script uses only Python's standard library — no pip installs are needed in
Resolve's Python environment. If you run it from an external terminal instead of
the menu, enable external scripting first (Preferences → System → General →
External scripting using: Local).

### Workflow

1. Start the backend on this machine: `uvicorn main:app` (port 8000).
2. In Resolve, select the Media Pool bin containing your song (`.mp3` or `.wav`).
3. Open the Console (**Workspace → Console**) to watch progress.
4. Run **Workspace → Scripts → Utility → resolve_stem_splitter**.

The script then:
- finds the first `.mp3`/`.wav` clip in the active bin and reads its file path from disk,
- sends the path to `POST /separate-local` (no file upload — both apps share the disk),
- polls the job every 5 s, printing elapsed time while HTDemucs runs
  (expect roughly the track's length on CPU),
- creates a sub-bin named `<clip> — stems` inside the active bin, and
- imports all six `.wav` stems into it via `AddItemListToMediaPool`.

Console output on success ends with:

```
Separation complete — 6 stems generated.
Imported 6 stems into bin '<clip> — stems':
  vocals  .../stems/htdemucs_6s/<track>/vocals.wav
  ...
```

## HTTP API

Separate (blocking — waits for Demucs, fine for curl):

```bash
curl -X POST http://127.0.0.1:8000/separate -F "file=@/path/to/song.mp3"
```

```json
{
  "uploaded_file": "temp_uploads/<uuid>_song.mp3",
  "stems": {
    "vocals": "stems/htdemucs_6s/<uuid>_song/vocals.wav",
    "drums": "stems/htdemucs_6s/<uuid>_song/drums.wav",
    "bass": "stems/htdemucs_6s/<uuid>_song/bass.wav",
    "guitar": "stems/htdemucs_6s/<uuid>_song/guitar.wav",
    "piano": "stems/htdemucs_6s/<uuid>_song/piano.wav",
    "other": "stems/htdemucs_6s/<uuid>_song/other.wav"
  }
}
```

Async variants (used by the web client and the Resolve script so no single
request runs long):

- `POST /separate-async` — multipart upload, returns `{"job_id": ...}`
- `POST /separate-local` — JSON `{"file_path": "/abs/path.mp3"}` for files already on disk
- `GET /jobs/{job_id}` — `{"status": "processing" | "done" | "error", ...}`

Song key (Gemini; requires `GEMINI_API_KEY` in `.env`; only paths inside `stems/` are accepted; the uploaded file is deleted from the Gemini File API after analysis):

```bash
curl -X POST http://127.0.0.1:8000/analyze-vocals \
  -H "Content-Type: application/json" \
  -d '{"vocals_path": "stems/htdemucs_6s/<uuid>_song/other.wav"}'
```

- `POST /analyze-vocals-async` + `GET /jobs/{id}` — non-blocking variant

Export all six stems as an uncompressed ZIP:

```bash
curl -OJ http://127.0.0.1:8000/export/<uuid>_song
```
