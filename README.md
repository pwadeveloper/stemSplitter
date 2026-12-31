# Stem Splitter

Split a song into six stems — **vocals, drums, bass, guitar, piano, other** — using Meta's HTDemucs (`htdemucs_6s`), with a web dashboard, Gemini-powered song-key detection, one-click ZIP export, and a DaVinci Resolve integration that imports stems straight into your Media Pool.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

No manual `.env` setup needed — the first time the server starts, it asks for
your `GEMINI_API_KEY` (used for song-key detection) and saves it to `.env` for
you. See **First boot** below.

## Run

Backend (port 8000):

```bash
uvicorn main:app --reload
```

Web client (port 3000 — proxies `/api/*` to the backend, no CORS needed):

```bash
cd client && npm run dev
```

**First boot:** if no `GEMINI_API_KEY` is configured yet, the server pauses and
prompts:

```
🔑 GEMINI_API_KEY not found. Please paste your API key from AI Studio to complete setup:
```

Paste a key from [AI Studio](https://aistudio.google.com/apikey) and hit Enter —
it's saved to `.env` automatically and never asked for again. Press Enter to
skip: stem separation works without it, only song-key detection needs it.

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
uvicorn main:app
```

No need to create `.env` by hand: on first boot the server detects a missing
`GEMINI_API_KEY`, prompts you to paste one (from
[AI Studio](https://aistudio.google.com/apikey)), and saves it to `.env`
automatically. Press Enter to skip — separation works without it; only
song-key detection needs the key.

**Leave this terminal running.** The script talks to it at `http://127.0.0.1:8000`.

The setup above is needed **once**. For every day after that, use the
one-click launchers below.

### ⚡ One-Click Server Launchers

Two launcher files live in the project root so you never have to type the
startup commands again — after a computer restart, just double-click. Each one
starts **both** the backend (port 8000) and the web dashboard
(http://localhost:3000):

| OS | File | What it does |
|---|---|---|
| macOS | `start_server.command` | Opens Terminal, starts the dashboard in the background, then the backend |
| Windows | `start_server.bat` | Starts the dashboard in its own window, then the backend |

**How to use:**

1. Double-click the launcher for your OS in the project root.
2. A terminal window opens and prints
   `Starting Stem Splitter backend at http://127.0.0.1:8000`.
   Give the dashboard a few seconds, then open **http://localhost:3000** —
   you're ready to work.
   (On the very first boot it may first ask you to paste your
   `GEMINI_API_KEY` — do that right in the same window; it's a one-time step.
   If the web dashboard's dependencies aren't installed yet, the launcher
   runs `npm install` for you first — also one-time. Node.js must be
   installed; without it the launcher still starts the backend.)
3. **Leave the window open** while you edit; closing it (or pressing `Ctrl+C`)
   stops the servers (on Windows, close the dashboard's own window too). If
   something fails, the window stays open so you can read the error instead
   of it flashing away.

**First-run notes (macOS only):**

- If double-clicking does nothing, grant execute permission once:
  `chmod +x start_server.command` in a terminal. (Cloning with `git` preserves
  the permission; downloading the repo as a ZIP strips it.)
- If Gatekeeper warns about an unidentified developer, right-click the file →
  **Open** → **Open** — also needed only once.

**Troubleshooting:** if the window shows `ERROR: .venv not found`, the one-time
Backend Setup above hasn't been run yet in this folder.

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

Song key (Gemini; requires `GEMINI_API_KEY` — the server prompts for it on first boot and stores it in `.env`; only paths inside `stems/` are accepted; the uploaded file is deleted from the Gemini File API after analysis):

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

## License

Stem Splitter is free and open-source software, released under the
**GNU General Public License v3.0 or later** (`GPL-3.0-or-later`).

Copyright (C) 2026 Osamudiamen Imasuen

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY
WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
PARTICULAR PURPOSE. See the GNU General Public License for more details.

The full text is in [LICENSE](LICENSE), and at
<https://www.gnu.org/licenses/gpl-3.0.html>.

In short: you can use, study, change and share this project, including
commercially. If you distribute it or a modified version, you must pass on the
same freedoms: keep it under the GPL, include the license, and make the source
code available.

Third-party dependencies, including [Demucs](https://github.com/adefossez/demucs)
(MIT), keep their own licenses.
