"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useState,
} from "react";
import { type Depth, depths, readTeaching, saveTeaching } from "./teaching";

type DepthContextValue = {
  depth: Depth;
  setDepth: (next: Depth) => void;
};

const DepthContext = createContext<DepthContextValue>({
  depth: "simple",
  setDepth: () => {},
});

export function DepthProvider({ children }: { children: ReactNode }) {
  const [depth, setDepthState] = useState<Depth>("simple");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("depth");
    if (fromUrl && depths.includes(fromUrl as Depth)) {
      setDepthState(fromUrl as Depth);
      return;
    }
    const saved = readTeaching("understood:default-depth");
    if (saved && depths.includes(saved as Depth)) {
      setDepthState(saved as Depth);
    }
  }, []);

  const setDepth = (next: Depth) => {
    setDepthState(next);
    saveTeaching("understood:default-depth", next);
  };

  return (
    <DepthContext.Provider value={{ depth, setDepth }}>
      {children}
    </DepthContext.Provider>
  );
}

export function useDepth() {
  return useContext(DepthContext);
}
