"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { Activity, LessonFocus } from "./contextual-lesson";
import {
  buildEvidenceByConcept,
  type ConceptProgressReport,
  isPracticedState,
  resolveConceptState,
} from "./mastery-evidence-panel";

type Topic = {
  id: string;
  name: string;
  description: string;
  prerequisites: string[];
  state: string;
  source: { path: string; line: number };
  examples?: { path: string; line: number; explanation?: string }[];
};
type Track = { id: string; name: string; topics: Topic[] };
type ProjectSection = {
  id: string;
  name: string;
  entries: {
    id: string;
    name: string;
    description: string;
    source: { path: string; line: number };
    surface: string;
  }[];
};

export function LearningPath({
  base,
  activity,
  evidenceReports,
  choose,
  open,
}: {
  base: string;
  activity?: Activity;
  evidenceReports?: ConceptProgressReport[];
  choose: (focus: LessonFocus) => void;
  open: (path: string, line: number) => void;
}) {
  const curriculum = useQuery({
    queryKey: [base, "curriculum"],
    queryFn: () =>
      api<{
        tracks: Track[];
        project_sections?: ProjectSection[];
        coverage_partial?: boolean;
      }>(`${base}/curriculum`),
  });
  if (curriculum.isPending)
    return <p role="status">Building your learning path…</p>;
  if (curriculum.error)
    return (
      <p role="alert">
        Could not load the learning path. {curriculum.error.message}
      </p>
    );
  if (
    !curriculum.data.tracks.length &&
    !curriculum.data.project_sections?.length
  )
    return <p>No learning path is available for this snapshot yet.</p>;
  const evidenceByConcept = buildEvidenceByConcept(evidenceReports);
  const names = new Map(
    curriculum.data.tracks.flatMap((track) =>
      track.topics.map((topic) => [topic.id, topic.name] as const),
    ),
  );
  return (
    <div className="learning-path">
      <div className="learning-path-intro">
        <h3>Your learning path</h3>
        <p>
          Explore concepts found in this snapshot, grouped by where they appear.
        </p>
      </div>
      {curriculum.data.coverage_partial && (
        <p role="status">
          This learning path covers only part of the indexed project.
        </p>
      )}
      {curriculum.data.project_sections?.map((section) => (
        <section key={section.id} className="learning-track">
          <div className="learning-track-heading">
            <h4>{section.name}</h4>
          </div>
          <ul>
            {section.entries.map((entry) => (
              <li key={entry.id}>
                <button
                  type="button"
                  onClick={() => open(entry.source.path, entry.source.line)}
                >
                  <span>
                    <strong>{entry.name}</strong>
                    <small>{entry.description}</small>
                    <small>
                      {entry.source.path}:{entry.source.line}
                    </small>
                  </span>
                  <span aria-hidden="true">↗</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      {curriculum.data.tracks.map((track, index) => {
        const completed = track.topics.filter((topic) =>
          isPracticedState(
            resolveConceptState(
              activity?.states[topic.id] ?? topic.state,
              evidenceByConcept.get(topic.id),
            ).state,
          ),
        ).length;
        return (
          <section key={track.id} className="learning-track">
            <div className="learning-track-heading">
              <span aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h4>{track.name}</h4>
              <span>
                {completed} / {track.topics.length} practiced
              </span>
            </div>
            <ul>
              {track.topics.map((topic) => {
                const resolved = resolveConceptState(
                  activity?.states[topic.id] ?? topic.state,
                  evidenceByConcept.get(topic.id),
                );
                return (
                  <li key={topic.id}>
                    <button
                      type="button"
                      onClick={() =>
                        choose({
                          id: topic.id,
                          path: topic.source.path,
                          line: topic.source.line,
                        })
                      }
                    >
                      <span>
                        <strong>{topic.name}</strong>
                        <small>{topic.description}</small>
                        {resolved.state !== "encountered" && (
                          <small>{resolved.label}</small>
                        )}
                      </span>
                      <span aria-hidden="true">↗</span>
                    </button>
                    {topic.prerequisites.length > 0 && (
                      <p className="text-sm text-muted">
                        Prerequisites:{" "}
                        {topic.prerequisites
                          .map((id) => names.get(id) ?? id.replaceAll("-", " "))
                          .join(", ")}
                      </p>
                    )}
                    {(topic.examples?.length ?? 0) > 0 && (
                      <details>
                        <summary>
                          {(topic.examples?.length ?? 0) > 1
                            ? "Choose another example"
                            : "View source example"}
                        </summary>
                        <ul>
                          {topic.examples?.map((example) => (
                            <li key={`${example.path}:${example.line}`}>
                              <button
                                type="button"
                                className="lesson-citation"
                                aria-label={`Open ${topic.name} example at ${example.path}:${example.line}`}
                                onClick={() =>
                                  choose({
                                    id: topic.id,
                                    path: example.path,
                                    line: example.line,
                                  })
                                }
                              >
                                {example.path}:{example.line}
                              </button>
                              {example.explanation?.trim() && (
                                <p className="text-sm text-muted">
                                  {example.explanation.trim()}
                                </p>
                              )}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
