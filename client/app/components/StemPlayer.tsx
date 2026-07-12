"use client";

import { useEffect, useRef, useState } from "react";

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds)) return "0:00";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function StemPlayer({
  label,
  glyph,
  src,
}: {
  label: string;
  glyph: string;
  src: string;
}) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;
    const onTime = () => setCurrentTime(audio.currentTime);
    const onMeta = () => setDuration(audio.duration);
    const onEnded = () => setPlaying(false);
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("loadedmetadata", onMeta);
    audio.addEventListener("ended", onEnded);
    return () => {
      audio.removeEventListener("timeupdate", onTime);
      audio.removeEventListener("loadedmetadata", onMeta);
      audio.removeEventListener("ended", onEnded);
    };
  }, []);

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (playing) {
      audio.pause();
    } else {
      audio.play();
    }
    setPlaying(!playing);
  };

  const seek = (event: React.MouseEvent<HTMLDivElement>) => {
    const audio = audioRef.current;
    const track = trackRef.current;
    if (!audio || !track || !duration) return;
    const rect = track.getBoundingClientRect();
    const ratio = Math.min(Math.max((event.clientX - rect.left) / rect.width, 0), 1);
    audio.currentTime = ratio * duration;
    setCurrentTime(audio.currentTime);
  };

  const progress = duration ? (currentTime / duration) * 100 : 0;

  return (
    <div className="rounded-xl border border-cream-200 bg-white/50 p-5 transition-colors hover:border-sage-200">
      <audio ref={audioRef} src={src} preload="metadata" />

      <div className="mb-4 flex items-baseline justify-between">
        <span className="text-sm font-medium tracking-wide text-ink-700">
          {label}
        </span>
        <span aria-hidden className="select-none text-xs text-sage-300">
          {glyph}
        </span>
      </div>

      <div className="flex items-center gap-4">
        <button
          onClick={toggle}
          aria-label={playing ? `Pause ${label}` : `Play ${label}`}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-sage-300 text-sage-600 transition-colors hover:bg-sage-100"
        >
          {playing ? (
            <svg width="11" height="12" viewBox="0 0 11 12" fill="currentColor">
              <rect x="1" width="3" height="12" rx="0.75" />
              <rect x="7" width="3" height="12" rx="0.75" />
            </svg>
          ) : (
            <svg
              width="12"
              height="12"
              viewBox="0 0 12 12"
              fill="currentColor"
              className="ml-0.5"
            >
              <path d="M2 1.3c0-.8.9-1.3 1.6-.9l7.2 4.7c.6.4.6 1.4 0 1.8L3.6 11.6c-.7.4-1.6-.1-1.6-.9V1.3z" />
            </svg>
          )}
        </button>

        <div className="min-w-0 flex-1">
          <div
            ref={trackRef}
            onClick={seek}
            className="group cursor-pointer py-2"
            role="slider"
            aria-label={`Seek ${label}`}
            aria-valuemin={0}
            aria-valuemax={Math.round(duration)}
            aria-valuenow={Math.round(currentTime)}
          >
            <div className="h-0.5 w-full overflow-hidden rounded-full bg-cream-200">
              <div
                className="h-full rounded-full bg-sage-400 transition-[width] duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
          <div className="flex justify-between font-mono text-[11px] tabular-nums text-ink-300">
            <span>{formatTime(currentTime)}</span>
            <span>{formatTime(duration)}</span>
          </div>
        </div>
      </div>
    </div>
  );
}
