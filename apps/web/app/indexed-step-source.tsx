"use client";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, type SourceFile, type SourceSlice } from "./api";

export function IndexedStepSource({
  base,
  path,
  line,
  open,
}: {
  base: string;
  path: string;
  line: number;
  open?: (path: string, line: number) => void;
}) {
  const [mobile, setMobile] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 700px)");
    const update = () => setMobile(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const query = useQuery({
    queryKey: [base, "journey-source", path, line],
    queryFn: async () => {
      const file = await api<SourceFile>(
        `${base}/file-at?path=${encodeURIComponent(path)}`,
      );
      return api<SourceSlice>(
        `${base}/files/${file.id}?start=${Math.max(1, line - 3)}&lines=9`,
      );
    },
    staleTime: Infinity,
  });
  const data = query.data;
  const contents = (
    <>
      <p>
        {path}:{line}
      </p>
      {query.isPending && <p role="status">Loading source…</p>}
      {query.isError && (
        <div role="alert" className="space-y-1">
          <p>Source for this step is unavailable.</p>
          <button
            type="button"
            className="action"
            onClick={() => query.refetch()}
          >
            Retry
          </button>
        </div>
      )}
      {data && (
        <pre>
          {data.text.split("\n").map((text, index) => {
            const number = data.start_line + index;
            return (
              <code key={number} data-active={number === line}>
                {number} {text}
                {"\n"}
              </code>
            );
          })}
        </pre>
      )}
      {open && (
        <button
          type="button"
          className="fg-source-link"
          onClick={() => open(path, line)}
        >
          Open exact source
        </button>
      )}
    </>
  );
  return (
    <aside className="journey-source" aria-label="Selected step source">
      {mobile ? (
        <details>
          <summary>Show indexed source</summary>
          {contents}
        </details>
      ) : (
        <>
          <h4>Indexed source</h4>
          {contents}
        </>
      )}
    </aside>
  );
}
