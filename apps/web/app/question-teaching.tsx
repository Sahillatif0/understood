"use client";

import { useState } from "react";
import { type Depth, DepthSelect } from "./teaching";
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
}: {
  blocks: QuestionBlock[];
  claims: TeachingClaim[];
  references: Reference[];
  uncertainties: string[];
  open?: (path: string, line: number) => void;
  identity: string;
}) {
  const [depth, setDepth] = useState<Depth>("simple");
  const citations = new Map(references.map((item) => [item.id, item]));
  const sequence = blocks.find(
    (block) => block.kind !== "analogy" && block.kind !== "experiment",
  );
  const joined =
    sequence &&
    blocks.find(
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
        <h2>Learn from this answer</h2>
        <DepthSelect
          label="Answer explanation depth"
          value={depth}
          change={setDepth}
        />
      </div>
      {[...new Map(blocks.map((block) => [JSON.stringify(block), block]))].map(
        ([key, block]) => {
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
              analogy={
                block === sequence ? joined?.illustrative_text : undefined
              }
            />
          );
        },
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
  open?: (path: string, line: number) => void;
  analogy?: string | null;
}) {
  const [active, setActive] = useState(0);
  const claim = claims[block.claim_indices[active]];
  if (!claim) return null;
  return (
    <section className="fg-lesson-section" aria-label={titles[block.kind]}>
      <h3>{titles[block.kind]}</h3>
      {(analogy || block.illustrative_text) && (
        <p className="fg-lesson-analogy">
          <strong>Mental model</strong>
          <br />
          {analogy || block.illustrative_text}
        </p>
      )}
      <div className="fg-lesson-current" aria-live="polite">
        {claim.support === "inferred" && <small>Static inference</small>}
        <p>{depth === "simple" ? (claim.simple ?? claim.text) : claim.text}</p>
      </div>
      {block.claim_indices.length > 1 && (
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
      )}
      <div className="fg-journey-description fg-lesson-reading" key={active}>
        {claim.citation_ids.map((id) => {
          const ref = citations.get(id);
          if (!ref) return null;
          const label = `${ref.path}:${ref.start_line}${depth === "technical" ? `–${ref.end_line}` : ""}`;
          return open ? (
            <button
              className="fg-source-link mr-3 break-all"
              type="button"
              key={id}
              onClick={() => open(ref.path, ref.start_line)}
            >
              {label}
            </button>
          ) : (
            <small key={id}>{label}</small>
          );
        })}
      </div>
    </section>
  );
}
