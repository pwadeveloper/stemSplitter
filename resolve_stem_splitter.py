"""Stem Splitter for DaVinci Resolve.

Finds the first .mp3/.wav clip in the Media Pool's current bin, sends its
file path to the local Stem Splitter FastAPI backend (which must be running:
`uvicorn main:app` on port 8000), waits for HTDemucs to separate it into six
stems (vocals, drums, bass, guitar, piano, other), then imports the stems
into a new sub-bin named after the clip.

WHERE TO SAVE THIS FILE so it appears in Workspace > Scripts inside Resolve:

  macOS:
    /Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility/
    (or the per-user equivalent under ~/Library/Application Support/...)
  Windows:
    %APPDATA%\\Blackmagic Design\\DaVinci Resolve\\Support\\Fusion\\Scripts\\Utility\\
  Linux:
    /opt/resolve/Fusion/Scripts/Utility/

  Saving under .../Scripts/Utility makes it show in Workspace > Scripts > Utility;
  .../Scripts/Comp also works (it will list under the Comp submenu instead).
  Restart Resolve (or reopen the menu) after copying the file, then run it
  from Workspace > Scripts with the Console open (Workspace > Console) to
  see progress output.

Requires only the Python standard library — no pip installs needed inside
Resolve's Python environment.
"""

import json
import sys
import time
import urllib.error
import urllib.request

BACKEND = "http://127.0.0.1:8000"
AUDIO_EXTENSIONS = (".mp3", ".wav")
POLL_INTERVAL_SECONDS = 5
STEM_ORDER = ("vocals", "drums", "bass", "guitar", "piano", "other")


# ---------------------------------------------------------------------------
# 1. Connect to the Resolve API.
#
# When run from Workspace > Scripts, Resolve injects a `resolve` global.
# The fallback import covers running the script from an external terminal
# (requires Resolve to be open and external scripting enabled in
# Preferences > System > General).
# ---------------------------------------------------------------------------
def get_resolve():
    app = globals().get("resolve")
    if app is not None:
        return app
    try:
        import DaVinciResolveScript as dvr_script
        return dvr_script.scriptapp("Resolve")
    except ImportError:
        print(
            "ERROR: Could not connect to DaVinci Resolve.\n"
            "Run this script from Workspace > Scripts inside Resolve, or make\n"
            "sure the DaVinciResolveScript module is on PYTHONPATH."
        )
        sys.exit(1)


def http_json(url: str, payload: dict | None = None) -> dict:
    """POST `payload` as JSON (or GET when payload is None) and parse the reply."""
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        try:
            detail = json.loads(detail).get("detail", detail)
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(f"Backend error ({error.code}): {detail}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(
            f"Could not reach the Stem Splitter backend at {BACKEND}.\n"
            f"Start it with: uvicorn main:app  ({error.reason})"
        ) from error


def main() -> None:
    resolve = get_resolve()

    project_manager = resolve.GetProjectManager()
    project = project_manager.GetCurrentProject()
    if project is None:
        print("ERROR: No project is currently open.")
        return
    media_pool = project.GetMediaPool()
    media_storage = resolve.GetMediaStorage()

    # -----------------------------------------------------------------------
    # 2. Find the first .mp3/.wav clip in the currently active bin.
    # -----------------------------------------------------------------------
    current_bin = media_pool.GetCurrentFolder()
    print(f"Scanning bin '{current_bin.GetName()}' for an audio clip...")

    source_path = None
    clip_name = None
    for clip in current_bin.GetClipList() or []:
        file_path = clip.GetClipProperty("File Path")
        if file_path and file_path.lower().endswith(AUDIO_EXTENSIONS):
            source_path = file_path
            clip_name = clip.GetName()
            break

    if source_path is None:
        print(
            "ERROR: No .mp3 or .wav clip found in the current bin.\n"
            "Select a bin containing an audio file in the Media Pool and rerun."
        )
        return

    print(f"Found clip: {clip_name}")
    print(f"File path:  {source_path}")

    # -----------------------------------------------------------------------
    # 3. Ask the backend to separate it, then poll the job until done.
    #    HTDemucs runs on the CPU and takes roughly the length of the song.
    # -----------------------------------------------------------------------
    job = http_json(f"{BACKEND}/separate-local", {"file_path": source_path})
    job_id = job["job_id"]
    print(f"Separation started (job {job_id}). This can take a few minutes...")

    started = time.monotonic()
    while True:
        time.sleep(POLL_INTERVAL_SECONDS)
        status = http_json(f"{BACKEND}/jobs/{job_id}")
        if status["status"] == "processing":
            elapsed = int(time.monotonic() - started)
            print(f"  ...separating ({elapsed // 60}:{elapsed % 60:02d} elapsed)")
            continue
        if status["status"] == "error":
            print(f"ERROR: Separation failed: {status.get('detail', 'unknown error')}")
            return
        break

    stems = status["stems"]
    print(f"Separation complete — {len(stems)} stems generated.")

    # -----------------------------------------------------------------------
    # 4. Create a sub-bin named after the clip, make it active, and import
    #    the six stems into it.
    # -----------------------------------------------------------------------
    bin_name = f"{clip_name.rsplit('.', 1)[0]} [Stems]"
    stem_bin = media_pool.AddSubFolder(current_bin, bin_name)
    if not stem_bin:
        print(f"ERROR: Could not create sub-bin '{bin_name}'.")
        return
    media_pool.SetCurrentFolder(stem_bin)

    stem_paths = [stems[name] for name in STEM_ORDER if name in stems]
    imported = media_storage.AddItemListToMediaPool(stem_paths)
    if not imported:
        print("ERROR: Resolve did not import the stem files.")
        return

    print(f"Imported {len(imported)} stems into bin '{bin_name}':")
    for name in STEM_ORDER:
        if name in stems:
            print(f"  {name:<7} {stems[name]}")
    print("Done.")


if __name__ == "__main__":
    main()
