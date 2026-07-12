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

## 🎛️ DaVinci Resolve Studio Quickstart

For editors who want isolated stems inside Resolve and nothing else — no web UI
required. Three steps: check the prerequisites, boot the backend once, install
the script. After that it's a single menu click per song.

### 1. Prerequisites

- **DaVinci Resolve Studio** (paid version) — required for Python scripting.
- **Enable scripting**: Preferences → System → General → set
  **External Scripting Using** to **Local**.
- **Python 3.9+** installed on your system.

### 2. Backend Setup

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate                    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
echo 'GEMINI_API_KEY=your-key-here' > .env   # optional — powers song-key detection
uvicorn main:app
```

**Leave this terminal running.** The script talks to it at `http://127.0.0.1:8000`.

**After a computer restart** you don't need to open a terminal manually — just
double-click the launcher in the project root to wake the server up:

- **macOS**: `start_server.command`
- **Windows**: `start_server.bat`

> **Note (macOS):** the first time only, you may need to grant the launcher
> execute permission — run `chmod +x start_server.command` in a terminal once.

### 3. Script Installation & Workflow

**Install the script** (one time) — copy `resolve_stem_splitter.py` to:

| OS | Path |
|---|---|
| macOS | `~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility/` |
| Windows | `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Utility\` |

Restart Resolve (or reopen the menu) and it appears in the Scripts menu.
No pip installs are needed — the script is pure Python standard library.

**Daily workflow:**

1. Keep the `uvicorn` terminal running in the background.
2. In the **Media Pool**, select the bin containing your target audio track
   (`.mp3` or `.wav` — for video clips, extract/export the audio first).
3. Run **Workspace → Scripts → Utility → resolve_stem_splitter**.
4. A new **`[Stems]`** sub-bin appears automatically with all **6 isolated
   tracks** — vocals, drums, bass, guitar, piano, other — each the full length
   of the source, so they stay perfectly aligned when placed on the timeline.

> **Tip:** Open **Workspace → Console** before running to watch live progress.
> Separation runs on the CPU and takes roughly the length of the song; the
> console prints elapsed time every few seconds, ending with
> `Imported 6 stems into bin '<clip> [Stems]'`.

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
