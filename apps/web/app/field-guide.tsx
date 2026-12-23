"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export const fieldGuideAssets = "/field-guide";

const shapes = {
  Today: "M2 10 12 2l10 8M5 9v12h5v-7h4v7h5V9",
  Understand: "m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5",
  Changes:
    "M6 7v10m12-9c0 6-12 2-12 9M6 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM6 17a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm12-13a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z",
  Knowledge:
    "M12 6v15M2 4c5-2 8 0 10 2 2-2 5-4 10-2v15c-4-1-7 0-10 2-3-2-6-3-10-2Z",
  Search: "M16 16l5 5m-3-10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z",
  Moon: "M20 15A9 9 0 0 1 9 4 9 9 0 1 0 20 15Z",
};

export function GuideIcon({ name }: { name: keyof typeof shapes }) {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.55"
      viewBox="0 0 24 24"
    >
      <path d={shapes[name]} />
    </svg>
  );
}

export function InkArrow() {
  return (
    <svg
      className="fg-ink-arrow"
      aria-hidden="true"
      viewBox="0 0 100 30"
      preserveAspectRatio="none"
    >
      <path pathLength="1" d="M2 23C29 20 52 7 92 12m-10-7 12 7-13 7" />
      <path d="M5 25C32 22 48 11 69 12" />
    </svg>
  );
}

export function GuideScenery() {
  const scene = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = scene.current;
    const pointer = matchMedia(
      "(hover: hover) and (pointer: fine) and (min-width: 1000px) and (prefers-reduced-motion: no-preference)",
    );
    let frame = 0;
    const move = (event: PointerEvent) => {
      if (
        !element ||
        !pointer.matches ||
        document.hidden ||
        scrollY > innerHeight
      )
        return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        element.style.setProperty(
          "--scene-x",
          `${(event.clientX / innerWidth - 0.5) * 10}px`,
        );
        element.style.setProperty(
          "--scene-y",
          `${(event.clientY / innerHeight - 0.5) * 6}px`,
        );
      });
    };
    window.addEventListener("pointermove", move, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", move);
    };
  }, []);
  return (
    <div className="fg-scene" aria-hidden="true" ref={scene}>
      <div className="fg-mountain" />
      <div className="fg-left-forest" />
      <div className="fg-paper" />
      <div className="fg-canopy" />
      <div className="fg-fox" />
      <div className="fg-foliage" />
      <div className="fg-ledge" />
    </div>
  );
}

export function FolderDiagram({
  paths,
  label,
  showPath = false,
}: {
  paths: string[];
  label: string;
  showPath?: boolean;
}) {
  const parts = paths[0]?.split("/") ?? [];
  const displayed =
    parts.length > 1
      ? parts
          .slice(-4)
          .map((segment, index, entries) =>
            index === entries.length - 1 ? segment : `${segment}/`,
          )
      : paths.slice(0, 4);
  return (
    <figure className="fg-folder-diagram" data-show-path={showPath}>
      <figcaption>{label}</figcaption>
      <div className="fg-folder-stack">
        {displayed.map((path, index) => (
          <div
            key={displayed.slice(0, index + 1).join("/")}
            className={index === displayed.length - 1 ? "fg-folder-active" : ""}
          >
            <span>{path}</span>
          </div>
        ))}
      </div>
      {paths[0] && (
        <div className="fg-folder-note">
          <InkArrow />
          <span>{showPath ? "File path" : "Changed file"}</span>
          {showPath ? (
            <ol className="fg-folder-path" aria-label={paths[0]}>
              {displayed.map((part, index) => (
                <li key={displayed.slice(0, index + 1).join("/")}>
                  <code>{part}</code>
                </li>
              ))}
            </ol>
          ) : (
            <code>{parts.at(-1)}</code>
          )}
        </div>
      )}
    </figure>
  );
}

export type GuideCommand = { label: string; action: () => void };

export function GuideCommands({ commands }: { commands: GuideCommand[] }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const query = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [index, setIndex] = useState(0);
  const matches = commands.filter(({ label }) =>
    label.toLowerCase().includes(text.toLowerCase()),
  );
  const open = useCallback(() => {
    if (dialog.current?.open) return;
    setText("");
    setIndex(0);
    dialog.current?.showModal();
    query.current?.focus();
  }, []);
  useEffect(() => {
    const shortcut = (event: KeyboardEvent) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === "k" &&
        !event.repeat
      ) {
        event.preventDefault();
        if (dialog.current?.open) dialog.current.close();
        else open();
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [open]);
  const run = (command?: GuideCommand) => {
    if (!command) return;
    dialog.current?.close();
    command.action();
  };
  return (
    <>
      <button
        type="button"
        className="fg-command-trigger"
        onClick={open}
        aria-label="Search or run a command"
        aria-haspopup="dialog"
      >
        <GuideIcon name="Search" /> <span>Search or run a command…</span>{" "}
        <kbd>Ctrl K</kbd>
      </button>
      <dialog
        ref={dialog}
        className="fg-command-dialog"
        aria-label="Workspace commands"
      >
        <div className="fg-command-input">
          <GuideIcon name="Search" />
          <input
            ref={query}
            value={text}
            placeholder="Find a page or action"
            aria-label="Find a page or action"
            onChange={(event) => {
              setText(event.target.value);
              setIndex(0);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                run(matches[index]);
              }
              if (
                (event.key === "ArrowDown" || event.key === "ArrowUp") &&
                matches.length
              ) {
                event.preventDefault();
                setIndex(
                  (previous) =>
                    (previous +
                      matches.length +
                      (event.key === "ArrowDown" ? 1 : -1)) %
                    matches.length,
                );
              }
            }}
          />
          <button
            className="action"
            type="button"
            onClick={() => dialog.current?.close()}
          >
            Esc
          </button>
        </div>
        <div className="fg-command-results" role="listbox" aria-label="Actions">
          {matches.map((command, position) => (
            <button
              type="button"
              role="option"
              key={command.label}
              aria-selected={position === index}
              data-active={position === index}
              onClick={() => run(command)}
            >
              {command.label}
            </button>
          ))}
          {!matches.length && <p role="status">No matching actions.</p>}
        </div>
      </dialog>
    </>
  );
}
