import { useEffect, useState } from "react";
import { readRules, ruleKey } from "./behavior-rules";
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
      <h2>Tracked rules</h2>
      {counts && counts.total > 0 && (
        <div className="dash-progress" aria-hidden="true">
          <i style={{ width: `${(100 * counts.current) / counts.total}%` }} />
        </div>
      )}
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
                : "All rules pinned to latest"}
      </strong>
      {counts && (
        <p>
          {counts.total
            ? counts.current +
              " of " +
              counts.total +
              " pinned to the latest snapshot"
            : "Open a source citation in Ask to save your first rule."}
        </p>
      )}
      <button type="button" className="dash-wide" onClick={open}>
        {pending ? "Compare rules" : "View rules"}
      </button>
    </section>
  );
}
