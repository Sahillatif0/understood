import { useLearningActivity } from "./contextual-lesson";
import { useConcepts } from "./knowledge";
import { StudioIcon } from "./studio-icon";
export function DashboardLearning({
  base,
  open,
}: {
  base: string;
  open: () => void;
}) {
  const concepts = useConcepts(base);
  const activity = useLearningActivity(base);
  const topics = concepts.data?.concepts ?? [];
  const explored = topics.filter(
    (t) =>
      activity.data?.states[t.id] &&
      activity.data.states[t.id] !== "not_started",
  ).length;
  const ready = !!concepts.data && !!activity.data;
  const ratio = topics.length ? explored / topics.length : 0;
  const due = activity.data?.reviews.length ?? 0;
  return (
    <section className="dashboard-tile dash-learning">
      <div className="dash-between">
        <div>
          <h2>Learning progress</h2>
          <p>Concepts explored</p>
        </div>
        <button
          className="dash-jump"
          type="button"
          onClick={open}
          aria-label="Open Learn"
        >
          <StudioIcon name="jump" />
        </button>
      </div>
      <div className="dash-meter">
        <svg viewBox="0 0 260 137" aria-hidden="true">
          {Array.from({ length: 24 }, (_, i) => {
            const angle = -90 + (i * 180) / 23;
            return (
              <rect
                key={angle}
                x="124.5"
                y="7"
                width="11"
                height="34"
                rx="5.5"
                transform={"rotate(" + angle + " 130 130)"}
                fill={
                  i < Math.round(24 * ratio)
                    ? "var(--violet)"
                    : "var(--meter-track, var(--solid))"
                }
              />
            );
          })}
        </svg>
        <strong>
          {ready && topics.length ? Math.round(100 * ratio) + "%" : "—"}
        </strong>
      </div>
      <p>
        {ready
          ? topics.length
            ? explored + " of " + topics.length + " concepts"
            : "No concepts indexed"
          : activity.isError || concepts.isError
            ? "Learning data unavailable"
            : "Loading progress…"}
      </p>
      <div className="dash-between dash-counts">
        <div>
          Remaining<strong>{ready ? topics.length - explored : "—"}</strong>
        </div>
        <div>
          Due for review<strong>{ready ? due : "—"}</strong>
        </div>
      </div>
    </section>
  );
}
