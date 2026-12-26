import { useCapabilityMap } from "./navigation-observations";
import { useSystemOverview } from "./system-overview";

export function ProjectIntro({
  base,
  open,
  explore,
}: {
  base: string;
  open: (path: string, line: number) => void;
  explore: () => void;
}) {
  const map = useCapabilityMap(base).data;
  const system = useSystemOverview(base).data;
  const intro = map?.opening_copy;
  const entries = Object.values(map?.entries ?? {})
    .flat()
    .slice(0, 3);
  const stack = [
    ...new Set([
      ...Object.keys(system?.architecture?.coverage?.languages ?? {}),
      ...(system?.architecture?.frameworks ?? []),
    ]),
  ].slice(0, 6);
  if (!intro && !entries.length && !stack.length) return null;
  return (
    <details className="mt-4 text-sm">
      <summary className="cursor-pointer text-muted">Project overview</summary>
      <section aria-label="Project overview" className="project-intro">
        {intro && (
          <p>
            {intro.text}{" "}
            <button
              type="button"
              className="fg-source-link"
              onClick={() => open(intro.path, intro.line)}
            >
              View source
            </button>
          </p>
        )}
        {stack.length > 0 && (
          <p className="text-sm text-muted">{stack.join(" / ")}</p>
        )}
        {entries.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <strong>Start here</strong>
            {entries.map((entry) => (
              <button
                type="button"
                className="fg-source-link"
                key={entry.id}
                onClick={() => open(entry.path, entry.line)}
              >
                {entry.label}
              </button>
            ))}
            <button type="button" className="action" onClick={explore}>
              Explore features
            </button>
          </div>
        )}
      </section>
    </details>
  );
}
