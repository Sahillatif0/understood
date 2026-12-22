export type LessonEvidenceInput = {
  id: string;
  path: string;
  start_line: number;
  end_line: number;
  observation: string;
  content?: string;
  partial?: boolean;
};

export type LessonObservationInput = {
  text: string;
  evidence_ids: string[];
};

export type EvidenceVisualMode = "generated" | "outline" | "indexed";

export type EvidenceTopicCategory =
  | "data-transform"
  | "control-flow"
  | "async-io"
  | "error-handling"
  | "state"
  | "routing-api"
  | "types-schema"
  | "testing"
  | "general";

export type EvidenceNode = {
  id: string;
  path: string;
  fileName: string;
  startLine: number;
  endLine: number;
  citationLabel: string;
  lineSpanLabel: string;
  observation: string;
  content?: string;
  partial: boolean;
  isFocus: boolean;
  linkedObservationIndices: number[];
};

export type EvidenceFileGroup = {
  path: string;
  fileName: string;
  nodes: EvidenceNode[];
  partialCount: number;
};

export type EvidenceObservationItem = {
  index: number;
  text: string;
  evidenceIds: string[];
  missingEvidenceIds: string[];
  hasPartialEvidence: boolean;
};

export type ConceptExampleOption = {
  id: string;
  label: string;
  summary: string;
  detail: string;
  outcome: string;
};

export type ConceptGeneralExample = {
  title: string;
  badge: string;
  disclaimer: string;
  prompt: string;
  defaultOptionId: string;
  options: ConceptExampleOption[];
};

export type LessonEvidenceModel = {
  lessonKey: string;
  conceptId: string;
  conceptName: string;
  topicCategory: EvidenceTopicCategory;
  topicLabel: string;
  topicPrompt: string;
  boundaryNote: string;
  generalExample: ConceptGeneralExample;
  mode: EvidenceVisualMode;
  excerptCount: number;
  fileCount: number;
  partialCount: number;
  observationCount: number;
  hasPartialEvidence: boolean;
  nodes: EvidenceNode[];
  fileGroups: EvidenceFileGroup[];
  observations: EvidenceObservationItem[];
  unlinkedNodeIds: string[];
  defaultSelectedId?: string;
};

export type BuildLessonEvidenceOptions = {
  conceptId: string;
  conceptName: string;
  evidence: LessonEvidenceInput[];
  observations?: LessonObservationInput[];
  focusPath?: string;
  focusLine?: number;
  mode: EvidenceVisualMode;
};

const TOPIC_PROFILES: Record<
  EvidenceTopicCategory,
  { label: string; prompt: string; patterns: RegExp[] }
> = {
  "data-transform": {
    label: "Collection & transform evidence",
    prompt:
      "Select an excerpt or observation to compare how each cited snippet handles data.",
    patterns: [
      /\bcomprehension(s)?\b/i,
      /\bfilter(s|ing)?\b/i,
      /\bmap(ping)?\b/i,
      /\breduce\b/i,
      /\blist(s)?\b/i,
      /\bdict(ionary|s)?\b/i,
      /\bset(s)?\b/i,
      /\biterat(or|ion|ing)\b/i,
      /\bgenerator(s)?\b/i,
      /\bcollection(s)?\b/i,
    ],
  },
  "control-flow": {
    label: "Branching & control evidence",
    prompt:
      "Select an excerpt to inspect each recorded condition or branch without assuming call order.",
    patterns: [
      /\bconditional(s)?\b/i,
      /\bbranch(es|ing)?\b/i,
      /\bguard(s)?\b/i,
      /\bloop(s|ing)?\b/i,
      /\bcontrol[- ]?flow\b/i,
      /\brecursion\b/i,
      /\bdispatch\b/i,
    ],
  },
  "async-io": {
    label: "Async & I/O boundary evidence",
    prompt:
      "Compare cited async or I/O excerpts individually; separate snippets do not establish timing.",
    patterns: [
      /\basync\b/i,
      /\bawait\b/i,
      /\bconcurren(cy|t)\b/i,
      /\bpromise(s)?\b/i,
      /\bstream(s|ing)?\b/i,
      /\bfetch\b/i,
      /\bworker(s)?\b/i,
      /\bqueue(s)?\b/i,
    ],
  },
  "error-handling": {
    label: "Failure & guard evidence",
    prompt:
      "Inspect each cited error-handling excerpt on its own; adjacent cards do not imply fallback order.",
    patterns: [
      /\bexception(s)?\b/i,
      /\berror(s)?\b/i,
      /\bretry\b/i,
      /\bfallback(s)?\b/i,
      /\bvalidat(e|ion)\b/i,
      /\bassert(ion|s)?\b/i,
    ],
  },
  state: {
    label: "State & lifecycle evidence",
    prompt:
      "Select an excerpt to examine each recorded state observation; layout does not show update sequence.",
    patterns: [
      /\bstate\b/i,
      /\bhook(s)?\b/i,
      /\beffect(s)?\b/i,
      /\bcache\b/i,
      /\bcontext\b/i,
      /\bmutation(s)?\b/i,
      /\bquery\b/i,
      /\bstore\b/i,
    ],
  },
  "routing-api": {
    label: "Endpoint & routing evidence",
    prompt:
      "Inspect cited request, route, or handler excerpts independently without implying request flow.",
    patterns: [
      /\broute(r|s|ing)?\b/i,
      /\bendpoint(s)?\b/i,
      /\bapi\b/i,
      /\bhttp\b/i,
      /\bmiddleware\b/i,
      /\bhandler(s)?\b/i,
      /\brequest\b/i,
      /\bresponse\b/i,
    ],
  },
  "types-schema": {
    label: "Type & schema evidence",
    prompt:
      "Compare cited type or schema excerpts directly; cards group excerpts by file, not runtime order.",
    patterns: [
      /\btype(s|script)?\b/i,
      /\bschema(s)?\b/i,
      /\binterface(s)?\b/i,
      /\bgeneric(s)?\b/i,
      /\bcontract(s)?\b/i,
      /\bmodel(s)?\b/i,
      /\btyping\b/i,
      /\bdataclass(es)?\b/i,
    ],
  },
  testing: {
    label: "Test & verification evidence",
    prompt:
      "Select a cited test excerpt to read what it checks; grouped excerpts do not imply test order.",
    patterns: [/\btest(s|ing)?\b/i, /\bfixture(s)?\b/i, /\bmock(s|ing)?\b/i],
  },
  general: {
    label: "Source evidence map",
    prompt:
      "Select an excerpt or observation to read the cited source evidence side by side.",
    patterns: [],
  },
};

const GENERAL_EXAMPLES: Record<
  EvidenceTopicCategory,
  Omit<ConceptGeneralExample, "badge" | "disclaimer">
> = {
  "data-transform": {
    title: "Filtering a sample list",
    prompt: "Switch the filter condition on a synthetic list [1, 2, 3, 4]:",
    defaultOptionId: "even",
    options: [
      {
        id: "even",
        label: "Keep even",
        summary: "[n for n in [1, 2, 3, 4] if n % 2 == 0]",
        detail: "Includes only items where the condition evaluates to true.",
        outcome: "Sample result: [2, 4]",
      },
      {
        id: "gt2",
        label: "Greater than 2",
        summary: "[n for n in [1, 2, 3, 4] if n > 2]",
        detail: "Drops values below the threshold without mutating the input.",
        outcome: "Sample result: [3, 4]",
      },
      {
        id: "all",
        label: "No filter",
        summary: "[n for n in [1, 2, 3, 4]]",
        detail: "Copies every element from the sample input as-is.",
        outcome: "Sample result: [1, 2, 3, 4]",
      },
    ],
  },
  "control-flow": {
    title: "Comparing guard outcomes",
    prompt: "Select a synthetic input state to compare which branch matches:",
    defaultOptionId: "both",
    options: [
      {
        id: "both",
        label: "Value present & allowed",
        summary: "if not value: return  |  if not allowed: return",
        detail: "Both guards pass, so the main branch is reached.",
        outcome: "Sample branch: main path",
      },
      {
        id: "missing",
        label: "Value missing",
        summary: "if not value: return early",
        detail: "Stops at the first failing guard before checking later ones.",
        outcome: "Sample branch: missing-value exit",
      },
      {
        id: "denied",
        label: "Present but disallowed",
        summary: "if not allowed: return early",
        detail:
          "Passes the presence check, then exits on the permission guard.",
        outcome: "Sample branch: access exit",
      },
    ],
  },
  "async-io": {
    title: "Inspecting async states",
    prompt: "Pick a generic promise or task state to compare handling:",
    defaultOptionId: "pending",
    options: [
      {
        id: "pending",
        label: "Pending",
        summary: "Awaiting external result",
        detail: "The caller waits for completion without a final value yet.",
        outcome: "Sample state: in progress",
      },
      {
        id: "resolved",
        label: "Resolved",
        summary: "Operation returned a value",
        detail: "Control can continue with the returned payload.",
        outcome: "Sample state: value available",
      },
      {
        id: "rejected",
        label: "Rejected",
        summary: "Operation failed or timed out",
        detail: "The failure path handles errors instead of a normal value.",
        outcome: "Sample state: error handled",
      },
    ],
  },
  "error-handling": {
    title: "Comparing valid vs invalid input",
    prompt: "Switch the synthetic input check to see both paths:",
    defaultOptionId: "valid",
    options: [
      {
        id: "valid",
        label: "Valid input",
        summary: "check(sample) passes",
        detail: "No exception is raised, so the caller receives the result.",
        outcome: "Sample outcome: normal return",
      },
      {
        id: "invalid",
        label: "Invalid input",
        summary: "raise ValueError('invalid')",
        detail: "Exits early into the nearest handler rather than returning.",
        outcome: "Sample outcome: error path",
      },
      {
        id: "fallback",
        label: "Handled fallback",
        summary: "except ValueError: return default",
        detail:
          "Catches the expected error explicitly and returns a documented fallback.",
        outcome: "Sample outcome: recovered value",
      },
    ],
  },
  state: {
    title: "Comparing state snapshots",
    prompt: "Pick an illustrative UI state snapshot to inspect:",
    defaultOptionId: "idle",
    options: [
      {
        id: "idle",
        label: "Idle",
        summary: "{ status: 'idle', data: null }",
        detail: "Initial snapshot before any request or update has occurred.",
        outcome: "Sample view: ready for input",
      },
      {
        id: "loading",
        label: "Loading",
        summary: "{ status: 'loading', data: null }",
        detail: "Indicates work is underway without displaying stale output.",
        outcome: "Sample view: progress indicator",
      },
      {
        id: "ready",
        label: "Ready",
        summary: "{ status: 'ready', data: [...] }",
        detail: "Holds the resolved value for rendering until replaced.",
        outcome: "Sample view: content shown",
      },
    ],
  },
  "routing-api": {
    title: "Comparing request shapes",
    prompt: "Choose a synthetic HTTP request to contrast route responses:",
    defaultOptionId: "ok",
    options: [
      {
        id: "ok",
        label: "GET /items",
        summary: "Matches list handler",
        detail: "Reads collection data without creating or modifying records.",
        outcome: "Sample response: 200 OK",
      },
      {
        id: "missing",
        label: "GET /items/missing",
        summary: "ID not found in store",
        detail: "Returns a not-found status instead of an item payload.",
        outcome: "Sample response: 404 Not Found",
      },
      {
        id: "create",
        label: "POST /items",
        summary: "Submits a new record payload",
        detail: "Validates the body before persisting a new entry.",
        outcome: "Sample response: 201 Created",
      },
    ],
  },
  "types-schema": {
    title: "Comparing schema checks",
    prompt:
      "Toggle a synthetic payload against a generic { id: string } contract:",
    defaultOptionId: "match",
    options: [
      {
        id: "match",
        label: "Matching field",
        summary: "{ id: 'abc' }",
        detail: "Every required field is present with the expected type.",
        outcome: "Sample check: conforms",
      },
      {
        id: "mismatch",
        label: "Missing required field",
        summary: "{}",
        detail:
          "Fails contract validation before downstream code assumes id exists.",
        outcome: "Sample check: mismatch",
      },
      {
        id: "wrong-type",
        label: "Wrong field type",
        summary: "{ id: 123 }",
        detail:
          "The key exists, but the value type differs from the expected string.",
        outcome: "Sample check: type error",
      },
    ],
  },
  testing: {
    title: "Comparing assertion outcomes",
    prompt: "Switch the synthetic actual value to compare test feedback:",
    defaultOptionId: "pass",
    options: [
      {
        id: "pass",
        label: "Actual matches expected",
        summary: "assertEqual(actual=4, expected=4)",
        detail: "Confirms the single checked behavior for this input case.",
        outcome: "Sample result: pass",
      },
      {
        id: "fail",
        label: "Actual differs",
        summary: "assertEqual(actual=3, expected=4)",
        detail: "Flags a discrepancy between observed output and expectation.",
        outcome: "Sample result: fail (3 != 4)",
      },
      {
        id: "edge-case",
        label: "Empty or boundary input",
        summary: "assertEqual(actual=[], expected=[])",
        detail:
          "Exercises boundary behavior that normal happy-path inputs can miss.",
        outcome: "Sample result: boundary checked",
      },
    ],
  },
  general: {
    title: "Reading a cited excerpt",
    prompt: "Switch reading focus to inspect the verified source above:",
    defaultOptionId: "purpose",
    options: [
      {
        id: "purpose",
        label: "Role & inputs",
        summary: "Look for parameters, props, or inputs named in the excerpt.",
        detail:
          "Separate what the code accepts from assumptions outside the snippet.",
        outcome: "Reading tip: confirm inputs first",
      },
      {
        id: "boundary",
        label: "Missing context",
        summary: "Note callers, imports, or lines cut off by partial excerpts.",
        detail:
          "Open the clickable citation to verify surrounding logic in full.",
        outcome: "Reading tip: check the full file",
      },
      {
        id: "change",
        label: "What if it changed?",
        summary: "Ask which callers or outputs depend on the lines shown.",
        detail:
          "Use the cited symbol names to trace impact before editing behavior.",
        outcome: "Reading tip: identify dependents first",
      },
    ],
  },
};

const GENERAL_EXAMPLE_DISCLAIMER =
  "Illustrative general example only — not executed from or verified against this project's runtime.";

const TOPIC_ORDER: EvidenceTopicCategory[] = [
  "data-transform",
  "control-flow",
  "async-io",
  "error-handling",
  "state",
  "routing-api",
  "types-schema",
  "testing",
];

function getBaseName(filePath: string): string {
  const segments = filePath.split(/[\\/]/);
  return segments[segments.length - 1] || filePath;
}

function formatLineSpan(startLine: number, endLine: number): string {
  if (!endLine || endLine <= startLine) {
    return `line ${startLine}`;
  }
  return `lines ${startLine}\u2013${endLine}`;
}

export function classifyEvidenceTopic(
  conceptId: string,
  conceptName: string,
): EvidenceTopicCategory {
  const haystack = `${conceptId} ${conceptName}`;
  for (const category of TOPIC_ORDER) {
    if (TOPIC_PROFILES[category].patterns.some((re) => re.test(haystack))) {
      return category;
    }
  }
  return "general";
}

function isNodeFocused(
  item: LessonEvidenceInput,
  focusPath?: string,
  focusLine?: number,
): boolean {
  if (!focusPath || item.path !== focusPath) return false;
  if (focusLine === undefined || focusLine <= 0) return true;
  const end = Math.max(item.end_line, item.start_line);
  return focusLine >= item.start_line && focusLine <= end;
}

export function buildLessonEvidenceModel(
  options: BuildLessonEvidenceOptions,
): LessonEvidenceModel | undefined {
  const {
    conceptId,
    conceptName,
    evidence,
    observations: rawObservations = [],
    focusPath,
    focusLine,
    mode,
  } = options;

  const seenIds = new Set<string>();
  const uniqueEvidence: LessonEvidenceInput[] = [];
  for (const item of evidence) {
    if (!item.id || seenIds.has(item.id)) continue;
    seenIds.add(item.id);
    uniqueEvidence.push(item);
  }

  if (uniqueEvidence.length === 0) return undefined;

  const topicCategory = classifyEvidenceTopic(conceptId, conceptName);
  const profile = TOPIC_PROFILES[topicCategory];

  const nodeMap = new Map<string, EvidenceNode>();
  const nodes: EvidenceNode[] = uniqueEvidence.map((item) => {
    const node: EvidenceNode = {
      id: item.id,
      path: item.path,
      fileName: getBaseName(item.path),
      startLine: item.start_line,
      endLine: item.end_line,
      citationLabel: `${item.path}:${item.start_line}`,
      lineSpanLabel: formatLineSpan(item.start_line, item.end_line),
      observation: item.observation,
      content: item.content,
      partial: Boolean(item.partial),
      isFocus: isNodeFocused(item, focusPath, focusLine),
      linkedObservationIndices: [],
    };
    nodeMap.set(node.id, node);
    return node;
  });

  // If focusPath matched multiple nodes and focusLine didn't narrow inside any range,
  // mark the first node in that file only if none matched by line range.
  if (focusPath && !nodes.some((node) => node.isFocus)) {
    const sameFile = nodes.find((node) => node.path === focusPath);
    if (sameFile) sameFile.isFocus = true;
  }

  const observations: EvidenceObservationItem[] = [];
  for (const raw of rawObservations) {
    const text = raw.text.trim();
    if (!text) continue;
    const index = observations.length;
    const evidenceIds: string[] = [];
    const missingEvidenceIds: string[] = [];
    const citedSet = new Set<string>();
    for (const id of raw.evidence_ids) {
      if (!id || citedSet.has(id)) continue;
      citedSet.add(id);
      const node = nodeMap.get(id);
      if (node) {
        evidenceIds.push(id);
        node.linkedObservationIndices.push(index);
      } else {
        missingEvidenceIds.push(id);
      }
    }
    observations.push({
      index,
      text,
      evidenceIds,
      missingEvidenceIds,
      hasPartialEvidence: evidenceIds.some((id) => nodeMap.get(id)?.partial),
    });
  }

  const fileGroups: EvidenceFileGroup[] = [];
  const groupMap = new Map<string, EvidenceFileGroup>();
  for (const node of nodes) {
    let group = groupMap.get(node.path);
    if (!group) {
      group = {
        path: node.path,
        fileName: node.fileName,
        nodes: [],
        partialCount: 0,
      };
      groupMap.set(node.path, group);
      fileGroups.push(group);
    }
    group.nodes.push(node);
    if (node.partial) group.partialCount += 1;
  }

  const partialCount = nodes.filter((node) => node.partial).length;
  const unlinkedNodeIds =
    observations.length > 0
      ? nodes
          .filter((node) => node.linkedObservationIndices.length === 0)
          .map((node) => node.id)
      : [];

  const focusNode = nodes.find((node) => node.isFocus);
  const defaultSelectedId = focusNode?.id ?? nodes[0]?.id;

  const lessonKey = [
    conceptId,
    focusPath ?? "",
    focusLine ?? "",
    mode,
    nodes.map((node) => node.id).join(","),
    observations.length,
  ].join("|");

  const boundaryNote =
    nodes.length > 1
      ? "Separate source excerpts are grouped for reading only; their layout does not imply execution sequence or call order."
      : "Single source excerpt shown for reading only; surrounding code and execution sequence are not inferred here.";

  const generalExampleTemplate = GENERAL_EXAMPLES[topicCategory];
  const generalExample: ConceptGeneralExample = {
    ...generalExampleTemplate,
    badge: "General example",
    disclaimer: GENERAL_EXAMPLE_DISCLAIMER,
  };

  return {
    lessonKey,
    conceptId,
    conceptName,
    topicCategory,
    topicLabel: profile.label,
    topicPrompt: profile.prompt,
    boundaryNote,
    generalExample,
    mode,
    excerptCount: nodes.length,
    fileCount: fileGroups.length,
    partialCount,
    observationCount: observations.length,
    hasPartialEvidence: partialCount > 0,
    nodes,
    fileGroups,
    observations,
    unlinkedNodeIds,
    defaultSelectedId,
  };
}
