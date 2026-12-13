"use client";

import { useState } from "react";
import { type Depth, DepthSelect } from "./teaching";
import {
  ComposedExperiment,
  DirectedStory,
  LessonIllustration,
  SourcePrediction,
  type TeachingVisual,
} from "./teaching-director";
import { Experiment } from "./teaching-experiment";
import { LessonMap, objectFor } from "./teaching-scene";
import { type ExperienceId, experienceId } from "./teaching-strategies";

export type TeachingClaim = {
  text: string;
  simple?: string | null;
  support?: "direct" | "inferred" | "unresolved" | null;
  citation_ids: string[];
};

export type QuestionBlock = {
  kind:
    | "story"
    | "decision"
    | "comparison"
    | "annotated_source"
    | "analogy"
    | "experiment";
  claim_indices: number[];
  illustrative_text?: string | null;
  scene?: ExperienceId | null;
};

type OpenSource = (
  path: string,
  line: number,
  opener: HTMLButtonElement,
) => void;

type Reference = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
};
const titles = {
  story: "Follow the implementation",
  decision: "Explore the conditions",
  comparison: "Compare the behaviors",
  annotated_source: "Read the implementation",
  analogy: "An analogy for the behavior",
  experiment: "Try a general example",
};

export function QuestionTeaching({
  blocks,
  claims,
  references,
  uncertainties,
  open,
  identity,
  visual,
  base,
  initialDepth = "simple",
}: {
  blocks: QuestionBlock[];
  claims: TeachingClaim[];
  references: Reference[];
  uncertainties: string[];
  open?: OpenSource;
  identity: string;
  visual?: TeachingVisual | null;
  base: string;
  initialDepth?: Depth;
}) {
  const [depth, setDepth] = useState<Depth>(initialDepth);
  const prediction = visual?.prediction;
  const predictionClaim = prediction && claims[prediction.claim];
  const citations = new Map(references.map((item) => [item.id, item]));
  const storyAnalogy =
    visual?.story && blocks.find((block) => block.kind === "analogy");
  const presented = visual?.story
    ? blocks.filter(
        (block) => block.kind !== "story" && block.kind !== "analogy",
      )
    : blocks;
  const sequence = presented.find(
    (block) => block.kind !== "analogy" && block.kind !== "experiment",
  );
  const joined =
    sequence &&
    presented.find(
      (block) =>
        block.kind === "analogy" &&
        block.claim_indices.join(",") === sequence.claim_indices.join(","),
    );
  return (
    <section
      className="fg-journey fg-visual-lesson"
      aria-label="Teaching from this answer"
    >
      <div className="fg-teaching-bar">
        <div>
          <p className="fg-section-marker">Source-backed lesson</p>
          <h2>{visual?.story?.title ?? "Learn from this answer"}</h2>
        </div>
        <DepthSelect
          label="Answer explanation depth"
          value={depth}
          change={setDepth}
        />
      </div>
      {visual?.story && (
        <DirectedStory
          story={visual.story}
          claims={claims}
          depth={depth}
          analogy={storyAnalogy ? storyAnalogy.illustrative_text : undefined}
          sources={(claim) => (
            <ClaimSources
              claim={claim}
              citations={citations}
              depth={depth}
              open={open}
            />
          )}
        />
      )}
      {[
        ...new Map(presented.map((block) => [JSON.stringify(block), block])),
      ].map(([key, block]) => {
        if (block === joined) return null;
        const scene = experienceId(block.scene);
        return block.kind === "experiment" ? (
          scene && (
            <Example
              key={key}
              scene={scene}
              depth={depth}
              identity={identity}
            />
          )
        ) : (
          <ReadingBlock
            key={key}
            block={block}
            depth={depth}
            claims={claims}
            citations={citations}
            open={open}
            analogy={block === sequence ? joined?.illustrative_text : undefined}
          />
        );
      })}
      {prediction && predictionClaim && (
        <SourcePrediction
          key={identity + JSON.stringify(prediction)}
          prediction={prediction}
          explanation={
            depth === "simple"
              ? (predictionClaim.simple ?? predictionClaim.text)
              : predictionClaim.text
          }
          sources={
            <ClaimSources
              claim={predictionClaim}
              citations={citations}
              depth={depth}
              open={open}
            />
          }
        />
      )}
      {visual?.experiment && (
        <ComposedExperiment experiment={visual.experiment} />
      )}
      {visual?.illustration && (
        <LessonIllustration brief={visual.illustration} base={base} />
      )}
      {uncertainties.length > 0 && (
        <section aria-label="What remains unknown">
          <h3>What remains unknown</h3>
          {[...new Set(uncertainties)].map((text) => (
            <p key={text}>{text}</p>
          ))}
        </section>
      )}
    </section>
  );
}

function Example({
  scene,
  depth,
  identity,
}: {
  scene: ExperienceId;
  depth: Depth;
  identity: string;
}) {
  const [predict, setPredict] = useState(false);
  return (
    <details className="fg-teaching-check">
      <summary>{titles.experiment}</summary>
      <p>
        General teaching example. Its outcomes describe the sample, not the
        repository.
      </p>
      <button
        type="button"
        className="action"
        aria-pressed={predict}
        onClick={() => setPredict(!predict)}
      >
        Try a prediction
      </button>
      <Experiment
        id={scene}
        depth={depth}
        mode={predict ? "check" : "example"}
        storageKey={`understood:question-example:${identity}:${scene}`}
      />
    </details>
  );
}

function ReadingBlock({
  block,
  depth,
  claims,
  citations,
  open,
  analogy,
}: {
  block: QuestionBlock;
  depth: Depth;
  claims: TeachingClaim[];
  citations: Map<string, Reference>;
  open?: OpenSource;
  analogy?: string | null;
}) {
  const [active, setActive] = useState(0);
  const claim = claims[block.claim_indices[active]];
  if (!claim) return null;
  return (
    <section className="fg-lesson-section" aria-label={titles[block.kind]}>
      <h3>{titles[block.kind]}</h3>
      <div className="fg-lesson-current" aria-live="polite">
        {claim.support === "inferred" && <small>Static inference</small>}
        <p>{depth === "simple" ? (claim.simple ?? claim.text) : claim.text}</p>
      </div>
      <ClaimSources
        claim={claim}
        citations={citations}
        depth={depth}
        open={open}
      />
      {block.claim_indices.length > 1 && (
        <>
          <nav className="fg-reading-steps" aria-label="Lesson steps">
            <button
              type="button"
              className="action"
              disabled={active === 0}
              onClick={() => setActive(active - 1)}
            >
              Previous step
            </button>
            <span>
              Step {active + 1} of {block.claim_indices.length}
            </span>
            <button
              type="button"
              className="action"
              disabled={active === block.claim_indices.length - 1}
              onClick={() => setActive(active + 1)}
            >
              Next step
            </button>
          </nav>
          <details className="fg-teaching-check">
            <summary>See all steps</summary>
            <LessonMap
              stops={block.claim_indices.map((index, position) => ({
                id: String(index),
                label: `Step ${position + 1}`,
                object: objectFor(
                  claims[index]?.simple ?? claims[index]?.text ?? "",
                ),
                boundary: claims[index]?.support === "inferred",
              }))}
              active={active}
              select={setActive}
            />
          </details>
        </>
      )}
      {(analogy || block.illustrative_text) && (
        <details className="fg-teaching-check">
          <summary>See the analogy</summary>
          <p className="fg-lesson-analogy">
            {analogy || block.illustrative_text}
          </p>
        </details>
      )}
    </section>
  );
}

function ClaimSources({
  claim,
  citations,
  depth,
  open,
}: {
  claim: TeachingClaim;
  citations: Map<string, Reference>;
  depth: Depth;
  open?: OpenSource;
}) {
  return (
    <div className="fg-journey-description fg-lesson-reading">
      {claim.citation_ids.map((id) => {
        const ref = citations.get(id);
        if (!ref) return null;
        const fullLabel = `${ref.path}:${ref.start_line}`;
        const filename = ref.path.split("/").at(-1) || ref.path;
        const label =
          depth === "simple"
            ? `Source: ${filename}, line ${ref.start_line}`
            : depth === "technical"
              ? `${fullLabel}–${ref.end_line}`
              : fullLabel;
        return open ? (
          <button
            className="fg-source-link fg-claim-source"
            type="button"
            title={fullLabel}
            key={id}
            onClick={(event) =>
              open(ref.path, ref.start_line, event.currentTarget)
            }
          >
            {label}
          </button>
        ) : (
          <small key={id} title={fullLabel}>
            {label}
          </small>
        );
      })}
    </div>
  );
}
