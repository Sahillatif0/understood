"use client";

import { useState } from "react";

type SourceConcept = {
  id: string;
  name: string;
  evidence: { path: string; start_line: number }[];
};

/** A file-finding exercise checked solely against indexed evidence. */
export function SourcePractice({
  concepts,
  open,
}: {
  concepts: SourceConcept[];
  open: (path: string, line: number) => void;
}) {
  const [round, setRound] = useState(0);
  const [answer, setAnswer] = useState<string>();
  const candidates = concepts.filter((concept) => {
    const paths = new Set(concept.evidence.map((entry) => entry.path));
    return (
      paths.size > 0 &&
      concepts.some((other) =>
        other.evidence.some((entry) => !paths.has(entry.path)),
      )
    );
  });
  const concept = candidates[round % Math.max(candidates.length, 1)];
  if (!concept) return null;
  const examples: { path: string; start_line: number }[] = [];
  const known = new Set<string>();
  for (const entry of concept.evidence) {
    if (!known.has(entry.path)) {
      known.add(entry.path);
      examples.push(entry);
    }
  }
  const correct =
    examples[Math.floor(round / candidates.length) % examples.length];
  const distractors = [
    ...new Set(
      concepts.flatMap((item) => item.evidence.map((entry) => entry.path)),
    ),
  ]
    .filter((path) => !known.has(path))
    .slice(0, 3);
  const choices = [...distractors];
  choices.splice(round % (choices.length + 1), 0, correct.path);

  return (
    <section
      className="practice-question space-y-3"
      aria-label="Find source practice"
    >
      <h3 className="font-semibold">Find the source</h3>
      <p>Which file contains an indexed example of {concept.name}?</p>
      <div className="grid gap-2">
        {choices.map((path) => (
          <button
            key={path}
            type="button"
            className="action text-left"
            disabled={!!answer}
            onClick={() => setAnswer(path)}
          >
            {path}
          </button>
        ))}
      </div>
      {answer && (
        <div role="status" className="practice-feedback space-y-2">
          <p>
            {answer === correct.path
              ? "Correct."
              : "The indexed example is in a different file."}
          </p>
          <p>
            The index records this example at line {correct.start_line}. Other
            files may also contain the concept.
          </p>
          <button
            type="button"
            className="fg-source-link"
            onClick={() => open(correct.path, correct.start_line)}
          >
            Open {correct.path}:{correct.start_line}
          </button>
          <button
            type="button"
            className="action"
            onClick={() => {
              setRound(round + 1);
              setAnswer(undefined);
            }}
          >
            Next source question
          </button>
        </div>
      )}
    </section>
  );
}
