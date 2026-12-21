import { useEffect, useState } from "react";
export function useAppearance() {
  const [mode, setMode] = useState<"light" | "dark">("light");
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    function sync() {
      let choice: string | null = null;
      try {
        choice = localStorage.getItem("understood:theme");
      } catch {}
      setMode(
        choice === "light" || choice === "dark"
          ? choice
          : media.matches
            ? "dark"
            : "light",
      );
    }
    sync();
    media.addEventListener("change", sync);
    window.addEventListener("storage", sync);
    return () => {
      media.removeEventListener("change", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return {
    mode,
    toggle: () => {
      const next = mode === "dark" ? "light" : "dark";
      setMode(next);
      try {
        localStorage.setItem("understood:theme", next);
      } catch {
        /* Session only. */
      }
    },
  };
}
