import { skipToken, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import type { Repository, Version } from "./api";
import { readLessons, type Session } from "./codebase-qa";
import { ActivityChart } from "./dashboard-chart";
import { DashboardLearning } from "./dashboard-learning";
import { DashboardRules } from "./dashboard-rules";
import { StudioIcon } from "./studio-icon";
import { useSystemOverview } from "./system-overview";

export type Destination =
  | "Ask"
  | "Today"
  | "Changes"
  | "Watch"
  | "Knowledge"
  | "saved";
export function Dashboard({
  repository,
  version,
  versions,
  open,
}: {
  repository: Repository;
  version: Version;
  versions: Version[];
  open: (page: Destination, index?: number) => void;
}) {
  const base = `/repositories/${repository.id}/versions/${version.id}`;
  const overview = useSystemOverview(base);
  const coverage = overview.data?.architecture?.coverage;
  const { data: session } = useQuery<Session>({
    queryKey: [base, "qa-session"],
    queryFn: skipToken,
    gcTime: 1800000,
  });
  const thread = session?.thread ?? [];
  const [saved, setSaved] = useState<number>();
  useEffect(() => {
    function load() {
      try {
        setSaved(readLessons(repository.id).length);
      } catch {
        setSaved(undefined);
      }
    }
    load();
    window.addEventListener("storage", load);
    return () => window.removeEventListener("storage", load);
  }, [repository.id]);
  const stats = [
    [
      "folder",
      coverage?.total_files ?? version.indexing_metrics?.files,
      "Indexed files",
      "Today",
    ],
    ["history", versions.length, "Snapshots", "Changes"],
    ["ask", thread.length, "Recent questions", "Ask"],
    ["save", saved, "Saved lessons", "saved"],
  ] as const;
  return (
    <div className="dash-board">
      <div className="dash-main">
        <div className="dash-metrics">
          {stats.map(([icon, value, label, to]) => (
            <button
              className="dashboard-tile dash-stat"
              data-metric={icon}
              key={label}
              type="button"
              onClick={() => open(to)}
            >
              <StudioIcon name={icon} />
              <strong>{value?.toLocaleString() ?? "—"}</strong>
              <span>{label}</span>
            </button>
          ))}
        </div>
        <ActivityChart
          versions={versions}
          languages={coverage?.languages ?? {}}
          loading={overview.isPending}
        />
        {overview.isError && (
          <div className="flex items-center gap-2 text-sm text-warn">
            <span role="alert">
              Could not load file counts for this revision.
            </span>
            <button
              className="action"
              type="button"
              onClick={() => overview.refetch()}
            >
              Retry file counts
            </button>
          </div>
        )}
        <h2 className="dash-section">Recent questions</h2>
        <div className="dashboard-tile dash-entries">
          {thread.slice(0, 3).map((turn, index) => (
            <button
              key={turn.id}
              type="button"
              onClick={() => open("Ask", index)}
            >
              <StudioIcon name="ask" />
              <span className="dash-question">{turn.question}</span>
              <small className="dash-source">
                {turn.response.citations[0]?.path.split("/").pop()}
              </small>
              <StudioIcon name="jump" />
            </button>
          ))}
          {!thread.length && (
            <button type="button" onClick={() => open("Ask")}>
              <StudioIcon name="ask" />
              <span className="dash-question dash-prompt">
                Ask about this snapshot
              </span>
              <StudioIcon name="jump" />
            </button>
          )}
        </div>
      </div>
      <div className="dash-side">
        <DashboardRules
          repoId={repository.id}
          latest={repository.latest_version?.id ?? version.id}
          open={() => open("Watch")}
        />
        <DashboardLearning base={base} open={() => open("Knowledge")} />
      </div>
    </div>
  );
}
