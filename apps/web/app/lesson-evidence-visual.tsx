"use client";

import { useId, useState } from "react";
import type {
  EvidenceTopicCategory,
  LessonEvidenceModel,
} from "./lesson-evidence-visual-logic";
import "./lesson-evidence-visual.css";

export {
  type BuildLessonEvidenceOptions,
  buildLessonEvidenceModel,
  type ConceptExampleOption,
  type ConceptGeneralExample,
  classifyEvidenceTopic,
  type EvidenceFileGroup,
  type EvidenceNode,
  type EvidenceObservationItem,
  type EvidenceTopicCategory,
  type EvidenceVisualMode,
  type LessonEvidenceInput,
  type LessonEvidenceModel,
  type LessonObservationInput,
} from "./lesson-evidence-visual-logic";

type EvidenceFilter = "all" | "partial" | "cited";

function TopicMark({ category }: { category: EvidenceTopicCategory }) {
  return (
    <svg
      className="fg-ev-icon"
      viewBox="0 0 18 18"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {category === "data-transform" && (
        <>
          <rect x="2" y="3" width="4" height="4" rx="1" />
          <rect x="2" y="11" width="4" height="4" rx="1" />
          <circle cx="13" cy="9" r="3" />
        </>
      )}
      {category === "control-flow" && (
        <>
          <polygon points="9,2 15,9 9,16 3,9" />
          <circle cx="9" cy="9" r="1.5" />
        </>
      )}
      {category === "async-io" && (
        <>
          <circle cx="5" cy="9" r="2.5" />
          <circle cx="13" cy="9" r="2.5" />
          <path d="M9 3v2M9 13v2" />
        </>
      )}
      {category === "error-handling" && (
        <>
          <path d="M9 2.5L15.5 14h-13z" />
          <path d="M9 7v3.2M9 12.2h.01" />
        </>
      )}
      {category === "state" && (
        <>
          <circle cx="9" cy="9" r="6" />
          <circle cx="9" cy="9" r="2.2" />
        </>
      )}
      {category === "routing-api" && (
        <>
          <rect x="2.5" y="3.5" width="5" height="4" rx="1" />
          <rect x="10.5" y="3.5" width="5" height="4" rx="1" />
          <rect x="6.5" y="10.5" width="5" height="4" rx="1" />
        </>
      )}
      {category === "types-schema" && (
        <>
          <rect x="2.5" y="3" width="13" height="12" rx="2" />
          <path d="M2.5 7.5h13M7.5 7.5V15" />
        </>
      )}
      {category === "testing" && (
        <>
          <rect x="2.5" y="2.5" width="13" height="13" rx="2.5" />
          <path d="M6 9.2l2 2 4-4.2" />
        </>
      )}
      {category === "general" && (
        <>
          <rect x="2.5" y="3" width="5.5" height="5" rx="1" />
          <rect x="10" y="3" width="5.5" height="5" rx="1" />
          <rect x="2.5" y="10" width="5.5" height="5" rx="1" />
          <rect x="10" y="10" width="5.5" height="5" rx="1" />
        </>
      )}
    </svg>
  );
}

export type LessonEvidenceVisualProps = {
  model?: LessonEvidenceModel;
  onOpen: (path: string, line: number) => void;
};

export function LessonEvidenceVisual({
  model,
  onOpen,
}: LessonEvidenceVisualProps) {
  const headingId = useId();
  const boundaryId = useId();
  const exampleHeadingId = useId();
  const exampleNoteId = useId();
  const currentKey = model?.lessonKey ?? "__empty__";

  const [trackedKey, setTrackedKey] = useState(currentKey);
  const [selectedNodeId, setSelectedNodeId] = useState<string | undefined>(
    model?.defaultSelectedId,
  );
  const [selectedObservationIndex, setSelectedObservationIndex] = useState<
    number | undefined
  >(undefined);
  const [filter, setFilter] = useState<EvidenceFilter>("all");
  const [exampleOptionId, setExampleOptionId] = useState<string | undefined>(
    model?.generalExample.defaultOptionId,
  );

  // Reset local selection and filter whenever the lesson changes, even if the
  // parent does not pass a React `key` prop.
  if (trackedKey !== currentKey) {
    setTrackedKey(currentKey);
    setSelectedNodeId(model?.defaultSelectedId);
    setSelectedObservationIndex(undefined);
    setFilter("all");
    setExampleOptionId(model?.generalExample.defaultOptionId);
  }

  if (!model || model.nodes.length === 0) return null;

  const activeObservation =
    selectedObservationIndex !== undefined
      ? model.observations[selectedObservationIndex]
      : undefined;

  const visibleNodeIds = new Set(
    model.nodes
      .filter((node) => {
        if (filter === "partial") return node.partial;
        if (filter === "cited") return node.linkedObservationIndices.length > 0;
        return true;
      })
      .map((node) => node.id),
  );

  const selectedNode =
    model.nodes.find((node) => node.id === selectedNodeId) ??
    model.nodes.find((node) => visibleNodeIds.has(node.id)) ??
    model.nodes[0];

  const highlightedNodeIds = new Set<string>(
    activeObservation ? activeObservation.evidenceIds : [],
  );

  const showPartialFilter = model.hasPartialEvidence && model.excerptCount > 1;
  const showCitedFilter =
    model.observations.length > 0 && model.unlinkedNodeIds.length > 0;
  const hasCustomState =
    filter !== "all" ||
    selectedObservationIndex !== undefined ||
    selectedNode.id !== model.defaultSelectedId;

  function resetView() {
    setFilter("all");
    setSelectedObservationIndex(undefined);
    setSelectedNodeId(model?.defaultSelectedId);
  }

  function handleSelectNode(nodeId: string) {
    setSelectedNodeId(nodeId);
    if (
      selectedObservationIndex !== undefined &&
      !model?.observations[selectedObservationIndex]?.evidenceIds.includes(
        nodeId,
      )
    ) {
      setSelectedObservationIndex(undefined);
    }
  }

  function handleToggleObservation(index: number) {
    if (!model) return;
    if (selectedObservationIndex === index) {
      setSelectedObservationIndex(undefined);
      return;
    }
    setSelectedObservationIndex(index);
    const firstValidId = model.observations[index]?.evidenceIds[0];
    if (firstValidId) {
      setSelectedNodeId(firstValidId);
      if (filter === "partial") {
        const node = model.nodes.find((item) => item.id === firstValidId);
        if (node && !node.partial) setFilter("all");
      }
    }
  }

  const activeExample =
    model.generalExample.options.find(
      (option) => option.id === exampleOptionId,
    ) ?? model.generalExample.options[0];
  const exampleModified =
    activeExample !== undefined &&
    activeExample.id !== model.generalExample.defaultOptionId;

  const visibleGroups = model.fileGroups
    .map((group) => ({
      ...group,
      nodes: group.nodes.filter((node) => visibleNodeIds.has(node.id)),
    }))
    .filter((group) => group.nodes.length > 0);

  return (
    <section
      className="fg-ev-map"
      aria-labelledby={headingId}
      aria-describedby={boundaryId}
      data-topic={model.topicCategory}
    >
      <div className="fg-ev-header">
        <div className="fg-ev-heading-group">
          <p className="fg-ev-kicker">
            <TopicMark category={model.topicCategory} />
            {model.topicLabel}
          </p>
          <h3 id={headingId}>Source evidence for {model.conceptName}</h3>
        </div>
        <ul className="fg-ev-stats" aria-label="Evidence summary">
          <li className="fg-ev-stat">
            {model.excerptCount}{" "}
            {model.excerptCount === 1 ? "excerpt" : "excerpts"}
          </li>
          <li className="fg-ev-stat">
            {model.fileCount} {model.fileCount === 1 ? "file" : "files"}
          </li>
          {model.observationCount > 0 && (
            <li className="fg-ev-stat">
              {model.observationCount}{" "}
              {model.observationCount === 1 ? "observation" : "observations"}
            </li>
          )}
          {model.hasPartialEvidence && (
            <li className="fg-ev-stat fg-ev-stat--partial">
              {model.partialCount} partial{" "}
              {model.partialCount === 1 ? "excerpt" : "excerpts"}
            </li>
          )}
        </ul>
      </div>

      <p id={boundaryId} className="fg-ev-boundary">
        {model.boundaryNote}
      </p>
      <p className="fg-ev-prompt">{model.topicPrompt}</p>

      {(showPartialFilter || showCitedFilter || hasCustomState) && (
        <fieldset className="fg-ev-toolbar">
          <legend className="fg-ev-sr-only">Filter excerpts</legend>
          <button
            type="button"
            className="fg-ev-filter"
            aria-pressed={filter === "all"}
            onClick={() => setFilter("all")}
          >
            All excerpts
          </button>
          {showPartialFilter && (
            <button
              type="button"
              className="fg-ev-filter"
              aria-pressed={filter === "partial"}
              onClick={() => setFilter("partial")}
            >
              Partial only ({model.partialCount})
            </button>
          )}
          {showCitedFilter && (
            <button
              type="button"
              className="fg-ev-filter"
              aria-pressed={filter === "cited"}
              onClick={() => setFilter("cited")}
            >
              Linked to observations
            </button>
          )}
          {hasCustomState && (
            <button
              type="button"
              className="fg-source-link"
              onClick={resetView}
            >
              Reset selection
            </button>
          )}
        </fieldset>
      )}

      <p className="fg-ev-sr-only" role="status" aria-live="polite">
        Showing {selectedNode.citationLabel}
        {selectedNode.partial ? " (partial excerpt)" : ""}.
        {activeObservation
          ? ` Highlighting ${activeObservation.evidenceIds.length} cited excerpt${activeObservation.evidenceIds.length === 1 ? "" : "s"} for selected observation.`
          : ""}
      </p>

      <div className="fg-ev-layout">
        <section className="fg-ev-groups" aria-label="Excerpts grouped by file">
          {visibleGroups.length === 0 ? (
            <p className="fg-ev-empty">No excerpts match the current filter.</p>
          ) : (
            visibleGroups.map((group) => (
              <div key={group.path} className="fg-ev-file-group">
                <div className="fg-ev-file-header">
                  <span className="fg-ev-file-path" title={group.path}>
                    {group.path}
                  </span>
                  <span>
                    {group.nodes.length}{" "}
                    {group.nodes.length === 1 ? "excerpt" : "excerpts"}
                  </span>
                </div>
                <div className="fg-ev-nodes">
                  {group.nodes.map((node) => {
                    const isSelected = selectedNode.id === node.id;
                    const isLinked = highlightedNodeIds.has(node.id);
                    const isDimmed =
                      activeObservation !== undefined &&
                      !isLinked &&
                      !isSelected;
                    return (
                      <button
                        key={node.id}
                        type="button"
                        className="fg-ev-node"
                        aria-pressed={isSelected}
                        data-linked={isLinked ? "true" : undefined}
                        data-dimmed={isDimmed ? "true" : undefined}
                        onClick={() => handleSelectNode(node.id)}
                      >
                        <span className="fg-ev-node-top">
                          <span className="fg-ev-node-line">
                            {node.lineSpanLabel}
                          </span>
                          <span className="fg-ev-badges">
                            {node.isFocus && (
                              <span className="fg-ev-badge fg-ev-badge--focus">
                                Focus
                              </span>
                            )}
                            {node.partial && (
                              <span className="fg-ev-badge fg-ev-badge--partial">
                                Partial
                              </span>
                            )}
                          </span>
                        </span>
                        <span className="fg-ev-node-meta">
                          {node.observation}
                        </span>
                        {node.linkedObservationIndices.length > 0 && (
                          <span className="fg-ev-badge">
                            {node.linkedObservationIndices.length}{" "}
                            {node.linkedObservationIndices.length === 1
                              ? "observation"
                              : "observations"}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </section>

        <article
          className="fg-ev-inspector"
          aria-label={`Selected evidence ${selectedNode.citationLabel}`}
        >
          <div className="fg-ev-inspector-head">
            <button
              type="button"
              className="lesson-citation"
              aria-label={`Open source ${selectedNode.citationLabel}`}
              onClick={() => onOpen(selectedNode.path, selectedNode.startLine)}
            >
              {selectedNode.citationLabel}
            </button>
            <div className="fg-ev-inspector-meta">
              <span>{selectedNode.lineSpanLabel}</span>
              {selectedNode.isFocus && (
                <span className="fg-ev-badge fg-ev-badge--focus">Focus</span>
              )}
              {selectedNode.partial && (
                <span className="fg-ev-badge fg-ev-badge--partial">
                  Partial excerpt
                </span>
              )}
            </div>
          </div>

          <p>{selectedNode.observation}</p>

          {selectedNode.content ? (
            <pre className="fg-ev-code">
              <code>{selectedNode.content}</code>
            </pre>
          ) : (
            <p className="fg-ev-empty">
              Source text is not included for this excerpt. Open the citation to
              read it in context.
            </p>
          )}

          {selectedNode.partial && (
            <p className="fg-ev-partial-note">
              Partial excerpt: shortened to fit the lesson. Open{" "}
              {selectedNode.citationLabel} for the full surrounding source.
            </p>
          )}
        </article>
      </div>

      {model.observations.length > 0 && (
        <div className="fg-ev-observations">
          <h4>Observations tied to excerpts</h4>
          <ul className="fg-ev-obs-list">
            {model.observations.map((obs) => {
              const isActive =
                selectedObservationIndex === obs.index ||
                (selectedObservationIndex === undefined &&
                  obs.evidenceIds.includes(selectedNode.id));
              return (
                <li
                  key={`${obs.index}-${obs.text}`}
                  className="fg-ev-obs-item"
                  data-active={isActive ? "true" : undefined}
                >
                  <button
                    type="button"
                    className="fg-ev-obs-toggle"
                    aria-pressed={selectedObservationIndex === obs.index}
                    onClick={() => handleToggleObservation(obs.index)}
                  >
                    {obs.text}
                  </button>
                  <div className="fg-ev-obs-cites">
                    {obs.evidenceIds.map((id) => {
                      const node = model.nodes.find((item) => item.id === id);
                      if (!node) return null;
                      return (
                        <button
                          key={id}
                          type="button"
                          className="lesson-citation"
                          aria-label={`Open source ${node.citationLabel}`}
                          onClick={() => {
                            setSelectedNodeId(node.id);
                            onOpen(node.path, node.startLine);
                          }}
                        >
                          {node.citationLabel}
                        </button>
                      );
                    })}
                    {obs.hasPartialEvidence && (
                      <span className="fg-ev-badge fg-ev-badge--partial">
                        Uses partial excerpt
                      </span>
                    )}
                    {obs.missingEvidenceIds.length > 0 && (
                      <span className="fg-ev-badge">
                        {obs.missingEvidenceIds.length} unavailable citation
                        {obs.missingEvidenceIds.length === 1 ? "" : "s"}
                      </span>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
          {model.unlinkedNodeIds.length > 0 && (
            <p className="fg-ev-empty">
              {model.unlinkedNodeIds.length}{" "}
              {model.unlinkedNodeIds.length === 1
                ? "excerpt is"
                : "excerpts are"}{" "}
              not cited by these observations and can still be inspected above.
            </p>
          )}
        </div>
      )}

      {activeExample && (
        <section
          className="fg-ev-example"
          aria-labelledby={exampleHeadingId}
          aria-describedby={exampleNoteId}
          data-topic={model.topicCategory}
        >
          <div className="fg-ev-example-head">
            <div className="fg-ev-example-title">
              <span className="fg-ev-badge fg-ev-badge--example">
                {model.generalExample.badge}
              </span>
              <h4 id={exampleHeadingId}>{model.generalExample.title}</h4>
            </div>
            {exampleModified && (
              <button
                type="button"
                className="fg-source-link"
                onClick={() =>
                  setExampleOptionId(model.generalExample.defaultOptionId)
                }
              >
                Reset example
              </button>
            )}
          </div>
          <p id={exampleNoteId} className="fg-ev-example-note">
            {model.generalExample.disclaimer}
          </p>
          <fieldset className="fg-ev-example-options">
            <legend>{model.generalExample.prompt}</legend>
            <div className="fg-ev-example-buttons">
              {model.generalExample.options.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  className="fg-ev-filter"
                  aria-pressed={activeExample.id === option.id}
                  onClick={() => setExampleOptionId(option.id)}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </fieldset>
          <div className="fg-ev-example-card" role="status" aria-live="polite">
            <code className="fg-ev-example-code">{activeExample.summary}</code>
            <p>{activeExample.detail}</p>
            <p className="fg-ev-example-outcome">{activeExample.outcome}</p>
          </div>
        </section>
      )}
    </section>
  );
}
