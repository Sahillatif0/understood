import { filterChange } from "./source-behavior";
import type { FilterLesson } from "./teaching";

export type Citation = {
  id: string;
  side: "before" | "after";
  path: string;
  version_id: string;
  start_line: number;
  end_line: number;
  content: string;
};

export type Capability = {
  id: string;
  side: "before" | "after";
  responsibility: string;
};

export type Annotation = {
  what_changed: string;
  before: string;
  after: string;
  implementation: string;
  significance: string;
  uncertainty: string;
  before_ids: string[];
  after_ids: string[];
};

export type Patch = { path: string; text: string; truncated: boolean };

export type ChangeGroup = {
  teaching?: FilterLesson;
  id: string;
  title: string;
  kind: string;
  paths: Record<string, string>;
  symbols: Record<string, [string, string][]>;
  routes: Record<string, [string, string, string][]>;
  capability_changes?: string[];
  dependency_changes: number;
  capabilities: Capability[];
  concepts: { id: string; name: string; evidence_id: string; line?: number }[];
  diffs: Record<string, { text: string; truncated: boolean }>;
  evidence: Citation[];
  limitations: string[];
};

export type StudyFilter = "all" | "lessons" | "concepts" | "behavior" | "tests";

export const KIND_LABELS: Record<string, string> = {
  new: "New interface",
  modified: "Modified implementation",
  removed: "Removed interface",
  refactor: "Source cleanup",
  architecture: "Architecture & dependencies",
  tests: "Tests",
  support: "Supporting changes",
  unmapped: "Implementation changes",
};

export const BEHAVIOR_KINDS = new Set([
  "new",
  "modified",
  "removed",
  "architecture",
]);

export function fileBasename(path: string): string {
  const parts = path.split(/[/\\]/);
  return parts[parts.length - 1] || path;
}

export function formatCommitDate(value: string | null): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return null;
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(parsed);
}

export function resolveEffectiveStudyFilter(
  filter: StudyFilter,
  counts: Record<StudyFilter, number>,
): StudyFilter {
  return filter === "all" || counts[filter] > 0 ? filter : "all";
}

export function matchesStudyFilter(
  group: Pick<ChangeGroup, "teaching" | "concepts" | "kind">,
  filter: StudyFilter,
): boolean {
  if (filter === "all") return true;
  if (filter === "lessons") return Boolean(group.teaching);
  if (filter === "concepts") return group.concepts.length > 0;
  if (filter === "behavior") return BEHAVIOR_KINDS.has(group.kind);
  return group.kind === "tests" || group.kind === "support";
}

export function detectChangeBehavior(group: Pick<ChangeGroup, "diffs">) {
  for (const [path, diff] of Object.entries(group.diffs)) {
    if (diff.truncated || !path.endsWith(".py")) continue;
    const detected = filterChange(diff.text);
    if (detected) return { ...detected, path };
  }
  return undefined;
}

export function changeGroupTitle(
  group: Pick<ChangeGroup, "title" | "paths" | "diffs">,
  behavior?: ReturnType<typeof detectChangeBehavior>,
): string {
  if (behavior) return behavior.title;
  if (group.title !== "Other implementation changes") return group.title;
  const files = Object.keys(group.paths);
  if (files.length === 1) return `Changes in ${fileBasename(files[0])}`;
  return "Source changes";
}
