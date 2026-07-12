"""Analyze a vocal stem with Gemini: transcribe lyrics and summarize themes."""

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors

load_dotenv()

# Alias tracking the current Flash model, so deprecations don't break us.
MODEL_NAME = "gemini-flash-latest"
PROMPT = (
    "Listen to this audio and identify the musical key the song is in. "
    "Respond in exactly this format:\n"
    "**Key:**\n<the key, e.g. 'A minor' or 'F# major'>\n"
    "**Notes:**\n<one short sentence on your confidence and the overall tonality>"
)
FILE_PROCESSING_TIMEOUT_SECONDS = 300  # full-song wavs can take a while


class GeminiAnalysisError(RuntimeError):
    """Raised when upload, processing, or generation fails."""


def _get_client() -> genai.Client:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise GeminiAnalysisError(
            "GEMINI_API_KEY is not set. Add it to the .env file in the project root."
        )
    return genai.Client(api_key=api_key)


def analyze_vocals(vocals_path: str | Path) -> str:
    """Upload a vocal stem via the Gemini File API and return the analysis text.

    The uploaded file is deleted from the Gemini API afterwards, whether or
    not generation succeeds.
    """
    vocals_path = Path(vocals_path)
    if not vocals_path.exists():
        raise GeminiAnalysisError(f"Vocal stem not found: {vocals_path}")

    client = _get_client()
    try:
        uploaded = client.files.upload(file=vocals_path)
    except genai_errors.APIError as exc:
        raise GeminiAnalysisError(f"Gemini upload failed: {exc.message}") from exc

    try:
        # The File API processes uploads asynchronously; wait until ACTIVE.
        deadline = time.monotonic() + FILE_PROCESSING_TIMEOUT_SECONDS
        while uploaded.state and uploaded.state.name == "PROCESSING":
            if time.monotonic() > deadline:
                raise GeminiAnalysisError(
                    f"Gemini file processing timed out for {uploaded.name}"
                )
            time.sleep(2)
            uploaded = client.files.get(name=uploaded.name)

        if uploaded.state and uploaded.state.name == "FAILED":
            raise GeminiAnalysisError(f"Gemini failed to process {vocals_path.name}")

        try:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=[PROMPT, uploaded],
            )
        except genai_errors.APIError as exc:
            raise GeminiAnalysisError(f"Gemini generation failed: {exc.message}") from exc
        if not response.text:
            raise GeminiAnalysisError("Gemini returned an empty response.")
        return response.text
    finally:
        try:
            client.files.delete(name=uploaded.name)
        except Exception:
            pass  # Best-effort cleanup; files auto-expire after 48h anyway.


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <vocals.wav>", file=sys.stderr)
        raise SystemExit(1)
    print(analyze_vocals(sys.argv[1]))
