import { useEffect, useState } from "react";
import { readRules, ruleKey } from "./behavior-rules";
import { StudioIcon } from "./studio-icon";
export function DashboardRules({
  repoId,
  latest,
  open,
}: {
  repoId: string;
  latest: string;
  open: () => void;
}) {
  const [counts, setCounts] = useState<{
    total: number;
    current: number;
  } | null>();
  useEffect(() => {
    function load() {
      try {
        const rules = readRules(ruleKey(repoId));
        setCounts({
          total: rules.length,
          current: rules.filter((r) => r.history[0].revision.id === latest)
            .length,
        });
      } catch {
        setCounts(null);
      }
    }
    load();
    window.addEventListener("storage", load);
    return () => window.removeEventListener("storage", load);
  }, [repoId, latest]);
  const pending = counts ? counts.total - counts.current : 0;
  return (
    <section className="dashboard-tile dash-rules">
      <div className="dash-between">
        <div>
          <h2>Tracked rules</h2>
          <p>Latest revision</p>
        </div>
        <button
          type="button"
          className="dash-jump"
          aria-label="Open tracked rules"
          onClick={open}
        >
          <StudioIcon name="jump" />
        </button>
      </div>
      <div className="dash-progress" aria-hidden="true">
        {Array.from({ length: counts?.total || 8 }, (_, index) => (
          <i
            key={String(index + 1)}
            data-current={index < (counts?.current ?? 0)}
          />
        ))}
      </div>
      <strong>
        {counts === null
          ? "Browser storage unavailable"
          : !counts
            ? "Loading rules…"
            : !counts.total
              ? "No rules tracked"
              : pending
                ? pending +
                  (pending === 1 ? " rule to compare" : " rules to compare")
                : "All rules pinned here"}
      </strong>
      <p>
        {counts?.total
          ? counts.current + " of " + counts.total + " pinned to latest"
          : "Save a rule from an Ask citation."}
      </p>
      <button type="button" className="dash-wide" onClick={open}>
        {pending ? "Compare rules" : "View rules"}
      </button>
    </section>
  );
}
