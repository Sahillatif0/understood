"use client";

import { type ReactNode, useEffect, useState } from "react";

export type SceneObject =
  | "message"
  | "collection"
  | "decision"
  | "storage"
  | "queue"
  | "actor"
  | "record"
  | "worker"
  | "credential"
  | "system"
  | "source";

export function objectFor(text: string): SceneObject {
  if (/\b(?:worker|runner|background|executor)\b/i.test(text)) return "worker";
  if (/\b(?:queue|job|claim)\b/i.test(text)) return "queue";
  if (/\b(?:token|auth|secret|key|password|credential|session)\b/i.test(text))
    return "credential";
  if (/\b(?:user|account|member|actor|profile|owner)\b/i.test(text))
    return "actor";
  if (/\b(?:record|document|report|schema|model|entry)\b/i.test(text))
    return "record";
  if (/\b(?:store|saved|cache|database|persist)\b/i.test(text))
    return "storage";
  if (/\b(?:check|condition|validate|guard|permission|rule)\b/i.test(text))
    return "decision";
  if (/\b(?:rows|list|filter|label|count|items|total|collection)\b/i.test(text))
    return "collection";
  if (
    /\b(?:request|response|inquiry|message|route|submit)\b|^at \//i.test(text)
  )
    return "message";
  if (/\b(?:parts|components|connections)\b/i.test(text)) return "system";
  return "source";
}

const forms: Record<SceneObject, string> = {
  message:
    "M20 31l61-7 4 41-61 7z M20 31l33 22 28-29 M24 72l20-27 M85 65L62 45",
  collection:
    "M21 33l49-9 11 14-49 10z M23 48l10 14 49-10 M25 62l11 14 49-11 M43 39l19-3",
  decision: "M52 21L83 49 52 77 21 49z M52 36v13m0 0l-13 10m13-10l13 10",
  storage:
    "M25 31c0-13 54-13 54 0s-54 13-54 0v35c0 13 54 13 54 0V31 M25 49c0 13 54 13 54 0",
  queue: "M26 34h52v39H26z M36 23h32v38H36z M43 34h17m-17 8h17m-17 8h11",
  actor: "M43 34a9 9 0 1 0 18 0 9 9 0 0 0-18 0 M32 72v-8q0-17 20-17t20 17v8z",
  record: "M30 25h44v48H30z M36 34h32m-32 11h32m-32 11h32m-18-19v32",
  worker:
    "M30 62h46v13H30z M40 66v5m8-5v5m9-5v5m9-5v5 M46 61V49l16-16-7-7-19 19v16 M62 33l11-5 6 6-6 8-7-3",
  credential:
    "M24 34l53-6 5 42-53 6z M35 52a6 6 0 1 0 12 0 6 6 0 0 0-12 0 M53 45l17-2m-16 11 15-2m-14 11 11-1",
  system:
    "M22 38h19v18H22z M67 24h16v16H67z M67 57h16v16H67z M41 47h12m0 0V32h14M53 47v18h14",
  source:
    "M28 22h39l11 12v41H28z M67 22v12h11 M39 44l-5 5 5 5m26-10l5 5-5 5m-7-15l-10 20",
};

export function LessonEmblem({ kind }: { kind: SceneObject }) {
  return (
    <svg viewBox="0 0 104 94" aria-hidden="true" className="fg-lesson-emblem">
      <path
        d="M11 75Q26 70 42 77t42-2M15 83Q42 78 55 84t35-4"
        className="fg-lesson-hatch"
      />
      <circle cx="52" cy="48" r="38" className="fg-lesson-halo" />
      <path d={forms[kind]} />
    </svg>
  );
}

export function LessonMap({
  stops,
  active,
  select,
  storyboard = false,
  allowPlayback = true,
}: {
  stops: {
    id: string;
    label: string;
    object: SceneObject;
    boundary?: boolean;
  }[];
  active: number;
  select: (index: number) => void;
  storyboard?: boolean;
  allowPlayback?: boolean;
}) {
  const [playing, setPlaying] = useState(false);
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(false);
  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setPrefersReducedMotion(mq.matches);
    const handler = (event: MediaQueryListEvent) =>
      setPrefersReducedMotion(event.matches);
    mq.addEventListener("change", handler);
    return () => mq.removeEventListener("change", handler);
  }, []);
  useEffect(() => {
    if (!playing || prefersReducedMotion) return;
    if (active >= stops.length - 1) {
      setPlaying(false);
      return;
    }
    const timer = window.setTimeout(() => select(active + 1), 3800);
    return () => window.clearTimeout(timer);
  }, [active, playing, prefersReducedMotion, select, stops.length]);
  return (
    <div
      className="fg-lesson-map"
      data-short={stops.length === 3}
      data-long={stops.length > 4}
      data-storyboard={storyboard}
    >
      <ol aria-label="Teaching stops">
        {stops.map((stop, index) => (
          <li
            key={stop.id}
            data-visited={index <= active}
            data-boundary={stop.boundary}
          >
            <button
              type="button"
              aria-current={index === active ? "step" : undefined}
              onClick={() => {
                setPlaying(false);
                select(index);
              }}
              onKeyDown={(event) => {
                if (event.key === "ArrowRight" && index < stops.length - 1) {
                  event.preventDefault();
                  setPlaying(false);
                  select(index + 1);
                } else if (event.key === "ArrowLeft" && index > 0) {
                  event.preventDefault();
                  setPlaying(false);
                  select(index - 1);
                }
              }}
            >
              <LessonEmblem kind={stop.object} />
              <span>
                {!storyboard && <small aria-hidden="true">{index + 1}.</small>}{" "}
                {stop.label}
              </span>
            </button>
          </li>
        ))}
      </ol>
      {allowPlayback && !prefersReducedMotion && stops.length > 1 && (
        <button
          type="button"
          className="fg-source-link fg-lesson-play"
          onClick={() => {
            if (!playing && active === stops.length - 1) select(0);
            setPlaying(!playing);
          }}
        >
          {playing
            ? "Pause walkthrough"
            : active === stops.length - 1
              ? "Replay walkthrough"
              : "Play walkthrough"}
        </button>
      )}
    </div>
  );
}

export function SampleFlow({
  steps,
  active,
  alternate,
  objects = ["message", "decision", "storage"],
}: {
  steps: readonly [ReactNode, ReactNode, ReactNode];
  active: number;
  alternate?: boolean;
  objects?: readonly [SceneObject, SceneObject, SceneObject];
}) {
  return (
    <ol
      className="fg-sample-flow"
      aria-label="Example stages"
      data-alternate={alternate}
    >
      {(["input", "operation", "outcome"] as const).map((slot, index) => (
        <li
          key={slot}
          data-reached={index <= active}
          aria-current={index === active ? "step" : undefined}
        >
          <LessonEmblem kind={objects[index]} />
          <span>
            {index <= active
              ? steps[index]
              : index === 1
                ? "Decision ahead"
                : "Result ahead"}
          </span>
        </li>
      ))}
    </ol>
  );
}
