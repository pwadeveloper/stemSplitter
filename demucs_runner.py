"""Utility for running Meta's HTDemucs source separation via subprocess."""

import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STEMS_DIR = BASE_DIR / "stems"

MODEL_NAME = "htdemucs_6s"
STEM_NAMES = ("vocals", "drums", "bass", "guitar", "piano", "other")


class DemucsError(RuntimeError):
    """Raised when the Demucs subprocess fails or produces no output."""


def separate_stems(input_path: str | Path, output_dir: str | Path = STEMS_DIR) -> dict[str, str]:
    """Run HTDemucs (6-source) on an audio file and return paths to six stems.

    Blocks until the Demucs subprocess completes. Output layout produced by
    Demucs is <output_dir>/<model>/<track_name>/<stem>.wav for each of
    vocals, drums, bass, guitar, piano, other.
    """
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "demucs",
        "-n",
        MODEL_NAME,
        "-o",
        str(output_dir),
        str(input_path),
    ]

    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise DemucsError(
            f"Demucs exited with code {result.returncode}:\n{result.stderr.strip()}"
        )

    track_dir = output_dir / MODEL_NAME / input_path.stem
    stems = {name: track_dir / f"{name}.wav" for name in STEM_NAMES}

    missing = [name for name, path in stems.items() if not path.exists()]
    if missing:
        raise DemucsError(
            f"Demucs finished but stems are missing: {', '.join(missing)} (looked in {track_dir})"
        )

    return {name: str(path) for name, path in stems.items()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <audio_file>", file=sys.stderr)
        raise SystemExit(1)
    for stem, path in separate_stems(sys.argv[1]).items():
        print(f"{stem}: {path}")
