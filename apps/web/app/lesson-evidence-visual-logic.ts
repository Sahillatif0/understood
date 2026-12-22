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

export type LessonEvidenceModel = {
  lessonKey: string;
  conceptId: string;
  conceptName: string;
  topicCategory: EvidenceTopicCategory;
  topicLabel: string;
  topicPrompt: string;
  boundaryNote: string;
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

  return {
    lessonKey,
    conceptId,
    conceptName,
    topicCategory,
    topicLabel: profile.label,
    topicPrompt: profile.prompt,
    boundaryNote,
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
