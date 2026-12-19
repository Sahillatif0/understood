import { api, type SourceFile, type SourceSlice, type Version } from "./api";

export type EvidenceSelection = {
  path: string;
  start_line: number;
  end_line: number;
};

export type EvidenceRange = Omit<EvidenceSelection, "path"> & { text: string };

export type RuleRevision = {
  revision: Pick<
    Version,
    "id" | "commit_sha" | "snapshot_hash" | "published_at"
  >;
  expected: string;
  example: string;
  testReference: string;
  evidence: EvidenceSelection & { text: string };
  reviewedAt: string;
  outcome:
    | "Created"
    | "Expected behavior retained"
    | "Behavior change confirmed";
};

export type BehaviorRule = { id: string; history: RuleRevision[] };

export type Comparison = {
  changed_dependencies?: string[];
  dependencies_truncated?: boolean;
  state:
    | "excerpt_unchanged"
    | "excerpt_changed"
    | "missing_file"
    | "ambiguous_excerpt";
  baseline: EvidenceRange;
  target: EvidenceRange | null;
  target_context: EvidenceRange | null;
};

export const ruleKey = (repoId: string) =>
  `understood:behavior-rules:v1:${repoId}`;
export const snapshotBase = (repoId: string, versionId: string) =>
  `/repositories/${repoId}/versions/${versionId}`;

export function readRules(key: string): BehaviorRule[] {
  const data = JSON.parse(localStorage.getItem(key) ?? "[]");
  if (
    !Array.isArray(data) ||
    !data.every(
      (rule) =>
        typeof rule?.id === "string" &&
        Array.isArray(rule.history) &&
        rule.history.length > 0 &&
        rule.history.every(
          (v: RuleRevision) =>
            typeof v?.revision?.id === "string" &&
            typeof v.revision.commit_sha === "string" &&
            typeof v.expected === "string" &&
            typeof v.example === "string" &&
            typeof v.testReference === "string" &&
            typeof v.outcome === "string" &&
            typeof v.reviewedAt === "string" &&
            typeof v.evidence?.path === "string" &&
            typeof v.evidence.text === "string" &&
            Number.isInteger(v.evidence.start_line) &&
            Number.isInteger(v.evidence.end_line),
        ),
    )
  ) {
    throw new Error(
      "Saved rules could not be read. Existing data was not changed.",
    );
  }
  return data;
}

export async function readEvidence(
  repoId: string,
  versionId: string,
  selection: EvidenceSelection,
  signal: AbortSignal,
): Promise<RuleRevision["evidence"]> {
  const { path, start_line: start, end_line: end } = selection;
  const count = end - start + 1;
  if (
    !path ||
    !Number.isSafeInteger(start) ||
    start < 1 ||
    !Number.isSafeInteger(end) ||
    count < 1 ||
    count > 100
  ) {
    throw new Error("Enter a repository path and a range of 1–100 lines.");
  }
  const base = snapshotBase(repoId, versionId);
  const file = await api<SourceFile>(
    `${base}/file-at?${new URLSearchParams({ path })}`,
    { signal },
  );
  const slice = await api<SourceSlice>(
    `${base}/files/${file.id}?start=${start}&lines=${count}`,
    { signal },
  );
  if (
    slice.path !== path ||
    slice.start_line !== start ||
    slice.end_line !== end ||
    !slice.text.trim()
  ) {
    throw new Error("Choose a complete source range that is not empty.");
  }
  return { ...selection, text: slice.text };
}

export function ruleMarkdown(rule: BehaviorRule) {
  const block = (text: string) => {
    const size = Math.max(2, ...(text.match(/`+/g) ?? []).map((s) => s.length));
    const fence = "`".repeat(size + 1);
    return `${fence}\n${text}\n${fence}`;
  };
  return [
    "# Understood: watched behavior",
    "Human-reviewed expectations with pinned source evidence. Not a test result.",
    ...rule.history.map(
      ({
        revision,
        evidence,
        expected,
        example,
        testReference,
        outcome,
        reviewedAt,
      }) =>
        [
          `## ${outcome}`,
          `Reviewed: ${reviewedAt}`,
          block(
            [
              `Commit: ${revision.commit_sha}`,
              ...(revision.snapshot_hash
                ? [`Worktree hash: ${revision.snapshot_hash}`]
                : []),
              `Source: ${evidence.path}:${evidence.start_line}–${evidence.end_line}`,
            ].join("\n"),
          ),
          "Expected behavior",
          block(expected),
          "Example input and expected outcome",
          block(example),
          ...(testReference
            ? ["Test reference (not run)", block(testReference)]
            : []),
          "Evidence",
          block(evidence.text),
        ].join("\n\n"),
    ),
    "",
  ].join("\n\n");
}
