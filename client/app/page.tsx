"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import StemPlayer from "./components/StemPlayer";

type StemPaths = {
  vocals: string;
  drums: string;
  bass: string;
  guitar: string;
  piano: string;
  other: string;
};

type Phase =
  | { name: "idle"; error?: string }
  | { name: "processing"; fileName: string }
  | { name: "ready"; stems: StemPaths };

type Analysis =
  | { status: "loading" }
  | { status: "done"; text: string }
  | { status: "error"; message: string };

const STEM_META: { key: keyof StemPaths; label: string; glyph: string }[] = [
  { key: "vocals", label: "Vocals", glyph: "声" },
  { key: "drums", label: "Drums", glyph: "鼓" },
  { key: "bass", label: "Bass", glyph: "低" },
  { key: "guitar", label: "Guitar", glyph: "弦" },
  { key: "piano", label: "Piano", glyph: "琴" },
  { key: "other", label: "Other", glyph: "他" },
];

const LOADING_PHRASES = [
  "Listening closely",
  "Separating the layers",
  "Finding the voice",
  "Tracing the rhythm",
  "Almost there",
];

/** Parse a response as JSON, degrading gracefully when a proxy or crash
 * returns plain text (e.g. "Internal Server Error"). */
async function readJson(response: Response): Promise<Record<string, unknown> & { detail?: string }> {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch {
    return { detail: text.slice(0, 200) || response.statusText };
  }
}

/** Convert an absolute server path into a URL served by the FastAPI static mount. */
function stemUrl(absolutePath: string): string {
  const marker = "/stems/";
  const index = absolutePath.indexOf(marker);
  const relative = index === -1 ? absolutePath : absolutePath.slice(index + marker.length);
  return `/api/stems/${relative.split("/").map(encodeURIComponent).join("/")}`;
}

/** Extract the unique <uuid>_song folder name from a stem's absolute path.
 * Paths look like .../stems/<model>/<folder>/<stem>.wav — model-agnostic so
 * switching Demucs models can't silently break the export link. */
function trackFolder(absolutePath: string): string {
  const marker = "/stems/";
  const index = absolutePath.indexOf(marker);
  if (index === -1) return "";
  return absolutePath.slice(index + marker.length).split("/")[1] ?? "";
}

/** Render Gemini's lightly-markdown'd response as clean typography. */
function AnalysisText({ text }: { text: string }) {
  const blocks = text.split(/\n+/).filter((line) => line.trim());
  return (
    <div className="space-y-4">
      {blocks.map((line, i) => {
        const heading = line.match(/^\*\*(.+?)\*\*:?\s*$/);
        if (heading) {
          return (
            <h3
              key={i}
              className="pt-2 text-xs font-medium uppercase tracking-[0.18em] text-sage-600"
            >
              {heading[1].replace(/:$/, "")}
            </h3>
          );
        }
        return (
          <p key={i} className="leading-relaxed text-ink-700">
            {line.replaceAll("**", "")}
          </p>
        );
      })}
    </div>
  );
}

function ProcessingState({ fileName }: { fileName: string }) {
  const [phraseIndex, setPhraseIndex] = useState(0);
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    const phrase = setInterval(
      () => setPhraseIndex((i) => (i + 1) % LOADING_PHRASES.length),
      6000,
    );
    const timer = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => {
      clearInterval(phrase);
      clearInterval(timer);
    };
  }, []);

  const minutes = Math.floor(elapsed / 60);
  const seconds = (elapsed % 60).toString().padStart(2, "0");

  return (
    <div className="animate-fade-up flex flex-col items-center py-24 text-center">
      <div className="relative mb-10 h-16 w-16">
        <div className="animate-breathe absolute inset-0 rounded-full border border-sage-400" />
        <div className="absolute inset-[22px] rounded-full bg-sage-400/60" />
      </div>
      <p className="mb-2 text-lg font-light text-ink-900">
        {LOADING_PHRASES[phraseIndex]}
        <span className="text-sage-500">…</span>
      </p>
      <p className="mb-6 max-w-xs text-sm leading-relaxed text-ink-500">
        Separating “{fileName}” into four stems. This runs on your CPU and can
        take about the length of the song.
      </p>
      <p className="font-mono text-xs tabular-nums text-ink-300">
        {minutes}:{seconds}
      </p>
    </div>
  );
}

export default function Home() {
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const analyzeVocals = useCallback(async (vocalsPath: string) => {
    setAnalysis({ status: "loading" });
    try {
      // Job + polling, like separation: a full-song Gemini round trip
      // (upload, processing, generation) can outlive the dev proxy's
      // timeout, so no single request is allowed to run long.
      const response = await fetch("/api/analyze-vocals-async", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ vocals_path: vocalsPath }),
      });
      const payload = await readJson(response);
      if (!response.ok) {
        throw new Error(payload.detail ?? "Analysis failed.");
      }

      let job;
      do {
        await new Promise((resolve) => setTimeout(resolve, 3000));
        const statusResponse = await fetch(`/api/jobs/${payload.job_id}`);
        job = await readJson(statusResponse);
        if (!statusResponse.ok) {
          throw new Error(job.detail ?? "Lost track of the analysis job.");
        }
      } while (job.status === "processing");

      if (job.status === "error") {
        throw new Error(job.detail ?? "Analysis failed.");
      }

      setAnalysis({ status: "done", text: job.analysis as string });
    } catch (error) {
      setAnalysis({
        status: "error",
        message: error instanceof Error ? error.message : "Analysis failed.",
      });
    }
  }, []);

  const handleFile = useCallback(
    async (file: File) => {
      const name = file.name.toLowerCase();
      if (!name.endsWith(".mp3") && !name.endsWith(".wav")) {
        setPhase({ name: "idle", error: "Only .mp3 and .wav files are supported." });
        return;
      }

      setPhase({ name: "processing", fileName: file.name });
      setAnalysis(null);

      try {
        // Kick off the job, then poll. A full song takes minutes of Demucs
        // processing — holding one request open that long trips the Next.js
        // dev proxy's timeout, so every request here stays short instead.
        const form = new FormData();
        form.append("file", file);
        const response = await fetch("/api/separate-async", {
          method: "POST",
          body: form,
        });
        const payload = await readJson(response);
        if (!response.ok) {
          throw new Error(payload.detail ?? "Separation failed.");
        }

        let job;
        do {
          await new Promise((resolve) => setTimeout(resolve, 3000));
          const statusResponse = await fetch(`/api/jobs/${payload.job_id}`);
          job = await readJson(statusResponse);
          if (!statusResponse.ok) {
            throw new Error(job.detail ?? "Lost track of the separation job.");
          }
        } while (job.status === "processing");

        if (job.status === "error") {
          throw new Error(job.detail ?? "Separation failed.");
        }

        const stems = job.stems as StemPaths;
        setPhase({ name: "ready", stems });
        // Detect the song's key automatically once stems are back. The
        // "other" stem carries the harmonic content (chords, keys, guitars),
        // which pins down the key far better than an isolated vocal melody.
        analyzeVocals(stems.other);
      } catch (error) {
        setPhase({
          name: "idle",
          error:
            error instanceof Error
              ? error.message
              : "Something went wrong while separating the track.",
        });
      }
    },
    [analyzeVocals],
  );

  const onDrop = useCallback(
    (event: React.DragEvent) => {
      event.preventDefault();
      setDragging(false);
      const file = event.dataTransfer.files[0];
      if (file) handleFile(file);
    },
    [handleFile],
  );

  const reset = () => {
    setPhase({ name: "idle" });
    setAnalysis(null);
  };

  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-6 pb-24 pt-16 sm:pt-24">
      {/* Header */}
      <header className="mb-16 flex items-baseline justify-between">
        <h1 className="text-sm font-medium uppercase tracking-[0.25em] text-ink-900">
          Stems
        </h1>
        <span aria-hidden className="select-none text-xs tracking-widest text-ink-300">
          音の分離
        </span>
      </header>

      {phase.name === "idle" && (
        <section className="animate-fade-up">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center rounded-2xl border-[1.5px] border-dashed px-8 py-28 text-center transition-colors duration-300 ${
              dragging
                ? "border-sage-400 bg-sage-100/60"
                : "border-sage-200 bg-cream-100/60 hover:border-sage-300 hover:bg-sage-100/30"
            }`}
          >
            <div className="mb-8 flex h-14 w-14 items-center justify-center rounded-full border border-sage-300 text-sage-500">
              <svg
                width="20"
                height="20"
                viewBox="0 0 20 20"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.25"
                strokeLinecap="round"
              >
                <path d="M10 14V3.5" />
                <path d="M5.5 8 10 3.5 14.5 8" />
                <path d="M3.5 16.5h13" />
              </svg>
            </div>
            <p className="mb-2 text-lg font-light text-ink-900">
              Drop your track here
            </p>
            <p className="text-sm text-ink-500">
              or click to browse — <span className="font-mono text-xs">.mp3 / .wav</span>
            </p>
            <input
              ref={inputRef}
              type="file"
              accept=".mp3,.wav,audio/mpeg,audio/wav"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handleFile(file);
                e.target.value = "";
              }}
            />
          </div>

          {phase.error && (
            <p className="mt-6 rounded-lg bg-clay-100 px-4 py-3 text-center text-sm text-clay-500">
              {phase.error}
            </p>
          )}
        </section>
      )}

      {phase.name === "processing" && <ProcessingState fileName={phase.fileName} />}

      {phase.name === "ready" && (
        <section className="animate-fade-up space-y-12">
          {/* Stem players */}
          <div>
            <div className="mb-6 flex items-baseline justify-between">
              <h2 className="text-xs font-medium uppercase tracking-[0.18em] text-ink-500">
                Separated stems
              </h2>
              <div className="flex items-baseline gap-5">
                <a
                  href={`/api/export/${encodeURIComponent(trackFolder(phase.stems.vocals))}`}
                  download
                  className="text-xs text-sage-600 opacity-80 transition-opacity hover:opacity-100"
                >
                  Export all
                </a>
                <button
                  onClick={reset}
                  className="text-xs text-ink-300 underline-offset-4 transition-colors hover:text-sage-600 hover:underline"
                >
                  Start over
                </button>
              </div>
            </div>
            <div className="grid gap-4 grid-cols-2 md:grid-cols-3">
              {STEM_META.map(({ key, label, glyph }) => (
                <StemPlayer
                  key={key}
                  label={label}
                  glyph={glyph}
                  src={stemUrl(phase.stems[key])}
                />
              ))}
            </div>
          </div>

          {/* Vocal analysis */}
          <div className="rounded-xl border border-cream-200 bg-white/50 p-8">
            <div className="mb-6 flex items-baseline justify-between">
              <h2 className="text-xs font-medium uppercase tracking-[0.18em] text-ink-500">
                Song key
              </h2>
              <span aria-hidden className="select-none text-xs text-sage-300">
                調
              </span>
            </div>

            {analysis?.status === "loading" && (
              <div className="flex items-center gap-3 py-4">
                <div className="animate-breathe h-2 w-2 rounded-full bg-sage-400" />
                <p className="text-sm text-ink-500">
                  Listening for the key…
                </p>
              </div>
            )}

            {analysis?.status === "done" && <AnalysisText text={analysis.text} />}

            {analysis?.status === "error" && (
              <p className="text-sm text-clay-500">{analysis.message}</p>
            )}
          </div>
        </section>
      )}

      {/* Footer */}
      <footer className="mt-24 text-center">
        <p className="text-[11px] tracking-wide text-ink-300">
          HTDemucs · Gemini — everything runs locally except vocal analysis
        </p>
      </footer>
    </main>
  );
}
