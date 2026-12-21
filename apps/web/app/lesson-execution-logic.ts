import type {
  collectionFilter,
  filterBehavior,
  settingsGate,
  TeachingObservation,
  teachingObservation,
  teachingObservations,
} from "./source-behavior";

export type SourceBehaviorParsers = {
  collectionFilter: typeof collectionFilter;
  filterBehavior: typeof filterBehavior;
  settingsGate: typeof settingsGate;
  teachingObservation: typeof teachingObservation;
  teachingObservations?: typeof teachingObservations;
};

export type SelectExecutionOptions = {
  focusLine?: number;
  conceptId?: string;
};

export function executionExerciseKey(exercise: ExecutionExercise): string {
  return exercise.kind === "choice-scenario"
    ? `${exercise.evidenceId}:${exercise.kind}:${exercise.variant}`
    : `${exercise.evidenceId}:${exercise.kind}`;
}

export type LessonEvidenceInput = {
  id: string;
  path: string;
  start_line: number;
  end_line?: number;
  content?: string;
};

export type ExecutionOption = {
  id: string;
  label: string;
};

export type ExecutionTraceStep = {
  label: string;
  value: string;
};

export type ExecutionResolution = {
  options: ExecutionOption[];
  correctId: string;
  explanation: string;
  trace: ExecutionTraceStep[];
};

export type ExecutionExercise =
  | {
      kind: "collection-filter";
      title: string;
      evidenceId: string;
      path: string;
      startLine: number;
      expression: string;
      prompt: string;
      hint: string;
      note: string;
      field: string;
      negated: boolean;
      collection: string;
      predicateSummary: string;
      defaultValue: boolean;
    }
  | {
      kind: "settings-gate";
      title: string;
      evidenceId: string;
      path: string;
      startLine: number;
      expression: string;
      prompt: string;
      hint: string;
      note: string;
      settings: string[];
      defaultPresent: Record<string, boolean>;
    }
  | {
      kind: "choice-scenario";
      variant:
        | "string-normalization"
        | "number-total"
        | "type-guard-400"
        | "not-found-404"
        | "job-202"
        | "claim-work";
      title: string;
      evidenceId: string;
      path: string;
      startLine: number;
      expression: string;
      prompt: string;
      hint: string;
      note: string;
      sampleLabel: string;
      scenarios: {
        id: string;
        label: string;
        prompt?: string;
        resolution: ExecutionResolution;
      }[];
    };

const BASE_NOTE =
  "Illustrates the cited rule using sample inputs. Does not run the project.";

export function resolveCollectionFilter(
  exercise: Extract<ExecutionExercise, { kind: "collection-filter" }>,
  fieldValue: boolean,
): ExecutionResolution {
  const passes = fieldValue !== exercise.negated;
  const conditionText = exercise.negated
    ? `not ${String(fieldValue)}`
    : String(fieldValue);
  return {
    options: [
      { id: "pass", label: "Passes the filter" },
      { id: "filtered", label: "Filtered out" },
    ],
    correctId: passes ? "pass" : "filtered",
    explanation: `${passes ? "This entry passes." : "This entry is filtered out."} ${exercise.predicateSummary}`,
    trace: [
      {
        label: "Sample entry",
        value: `{ "${exercise.field}": ${fieldValue ? "True" : "False"} }`,
      },
      {
        label: "Evaluate predicate",
        value: `${conditionText} -> ${passes ? "True" : "False"}`,
      },
      {
        label: "Result",
        value: passes ? "Included in returned list" : "Excluded from list",
      },
    ],
  };
}

export function resolveSettingsGate(
  exercise: Extract<ExecutionExercise, { kind: "settings-gate" }>,
  present: Record<string, boolean>,
): ExecutionResolution {
  const missing = exercise.settings.filter((key) => !present[key]);
  const stops = missing.length > 0;
  return {
    options: [
      { id: "error", label: 'Returns { status: "error", ... } early' },
      {
        id: "fetch",
        label: "Passes guard into the try { ... await fetch(...) } block",
      },
    ],
    correctId: stops ? "error" : "fetch",
    explanation: stops
      ? `Because ${missing.join(", ")} ${missing.length === 1 ? "is" : "are"} missing, the guard stops and returns an error before the try block.`
      : "All checked settings are present, so execution passes this guard into the try block containing await fetch(...). Whether fetch executes and whether delivery succeeds depend on the code inside the block and the external service.",
    trace: [
      {
        label: "Read process.env",
        value: exercise.settings
          .map((key) => `${key}: ${present[key] ? "set" : "missing"}`)
          .join(", "),
      },
      {
        label: "Guard condition",
        value: exercise.settings.map((key) => `!${key}`).join(" || "),
      },
      {
        label: "Branch taken",
        value: stops
          ? 'Early return { status: "error", ... }'
          : "Continues past guard into try { ... await fetch(...) }",
      },
    ],
  };
}

function normalizeLines(source: string): string[] {
  return source.split(/\r?\n/);
}

function firstMatchingLine(
  source: string,
  pattern: RegExp,
): string | undefined {
  for (const line of normalizeLines(source)) {
    if (pattern.test(line)) return line.trim();
  }
}

function matchedLines(source: string, patterns: RegExp[]): string | undefined {
  const lines = normalizeLines(source);
  const picked: string[] = [];
  for (const pattern of patterns) {
    const line = lines.find((candidate) => pattern.test(candidate))?.trim();
    if (line && !picked.includes(line)) picked.push(line);
  }
  return picked.length > 0 ? picked.join("\n") : undefined;
}

function settingsGateExpression(source: string, settings: string[]): string {
  const match =
    /if\s*\((!\w+(?:\s*\|\|\s*!\w+)+)\)\s*\{\s*return \{\s*status:\s*["']error["'][^}]*}\s*;\s*}/m.exec(
      source.replace(/\r\n/g, "\n"),
    );
  if (match) {
    return match[0].replace(/\s+/g, " ").trim();
  }
  return `if (${settings.map((key) => `!${key}`).join(" || ")}) { return { status: "error", ... }; }`;
}

export function buildExecutionExercise(
  item: LessonEvidenceInput,
  parsers: SourceBehaviorParsers,
): ExecutionExercise | undefined {
  const source = item.content ?? "";
  if (!source.trim()) return undefined;

  const predicate = parsers.collectionFilter(source);
  if (predicate) {
    const matchedLine =
      firstMatchingLine(
        source,
        /^\s*return \[([A-Za-z_]\w*) for \1 in ([A-Za-z_]\w*) if (not )?\1\[(['"])([A-Za-z_]\w*)\4\]\]\s*$/,
      ) ?? `${predicate.negated ? "not " : ""}entry["${predicate.field}"]`;
    return {
      kind: "collection-filter",
      title: "Predict the filter result",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: matchedLine,
      prompt: `For the sample entry below, does it stay in the returned list?`,
      hint: predicate.negated
        ? `Watch for "not": only entries where ${predicate.field} is falsy pass.`
        : `Entries pass only when ${predicate.field} evaluates as truthy.`,
      note: BASE_NOTE,
      field: predicate.field,
      negated: predicate.negated,
      collection: predicate.collection,
      predicateSummary: parsers.filterBehavior(predicate),
      defaultValue: true,
    };
  }

  const settings = parsers.settingsGate(source);
  if (settings && settings.length >= 2) {
    const defaultPresent: Record<string, boolean> = {};
    settings.forEach((key, index) => {
      defaultPresent[key] = index !== 0;
    });
    return {
      kind: "settings-gate",
      title: "Trace the settings guard",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: settingsGateExpression(source, settings),
      prompt: "With the settings toggled above, what does this guard do next?",
      hint: "The || (OR) condition stops execution as soon as any single required setting is missing.",
      note: `${BASE_NOTE} An attempted fetch does not confirm external delivery.`,
      settings,
      defaultPresent,
    };
  }

  const observations: TeachingObservation[] = parsers.teachingObservations
    ? parsers.teachingObservations(source)
    : (() => {
        const single = parsers.teachingObservation(source);
        return single ? [single] : [];
      })();
  if (observations.length === 0) return undefined;

  for (const observation of observations) {
    const exercise = buildObservationExercise(item, source, observation);
    if (exercise) return exercise;
  }
  return undefined;
}

function buildObservationExercise(
  item: LessonEvidenceInput,
  source: string,
  observation: TeachingObservation,
): ExecutionExercise | undefined {
  if (observation.kind === "string-normalization") {
    const expr =
      firstMatchingLine(
        source,
        /^[ \t]*return [\w$]+\.trim\(\)\.toLowerCase\(\)[ \t]*;?[ \t]*$/,
      ) ?? "return value.trim().toLowerCase()";
    return {
      kind: "choice-scenario",
      variant: "string-normalization",
      title: "Predict the cleaned label",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt: "What string is returned for the selected sample input?",
      hint: "Apply .trim() first (removes outer whitespace only, keeping interior spaces), then .toLowerCase().",
      note: BASE_NOTE,
      sampleLabel: "Sample input",
      scenarios: [
        {
          id: "hello",
          label: '"  Hello World  "',
          resolution: {
            options: [
              { id: "trimmed-lower", label: '"hello world"' },
              { id: "no-trim", label: '"  hello world  "' },
              { id: "stripped-all", label: '"helloworld"' },
            ],
            correctId: "trimmed-lower",
            explanation:
              ".trim() removes spaces at the start and end while keeping the space between words, then .toLowerCase() converts all letters to lowercase.",
            trace: [
              { label: "Input", value: '"  Hello World  "' },
              { label: "After .trim()", value: '"Hello World"' },
              { label: "After .toLowerCase()", value: '"hello world"' },
            ],
          },
        },
        {
          id: "api-key",
          label: '"  API Key  "',
          resolution: {
            options: [
              { id: "trimmed-lower", label: '"api key"' },
              { id: "upper-trimmed", label: '"API Key"' },
              { id: "stripped-all", label: '"apikey"' },
            ],
            correctId: "trimmed-lower",
            explanation:
              "Both string methods run in order: outer whitespace is removed first, then uppercase letters become lowercase. Interior whitespace stays.",
            trace: [
              { label: "Input", value: '"  API Key  "' },
              { label: "After .trim()", value: '"API Key"' },
              { label: "After .toLowerCase()", value: '"api key"' },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "number-total") {
    const expr =
      firstMatchingLine(source, /^[ \t]*return sum\([\w]+\)\s*$/) ??
      "return sum(values)";
    return {
      kind: "choice-scenario",
      variant: "number-total",
      title: "Predict the total",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt:
        "With ordinary whole numbers and standard addition, what does this return?",
      hint: "Add the numbers together into a single total rather than counting how many items are present.",
      note: `${BASE_NOTE} Assumes ordinary whole numbers and standard addition.`,
      sampleLabel: "Sample numbers",
      scenarios: [
        {
          id: "two",
          label: "[3, 4]",
          resolution: {
            options: [
              { id: "7", label: "7" },
              { id: "2", label: "2" },
              { id: "34", label: "34" },
            ],
            correctId: "7",
            explanation:
              "Standard addition combines 3 and 4 into a single total of 7. What happens for unexpected inputs depends on the resolved implementation.",
            trace: [
              { label: "Sample values", value: "[3, 4]" },
              { label: "Combine with sum()", value: "3 + 4" },
              { label: "Returned total", value: "7" },
            ],
          },
        },
        {
          id: "three",
          label: "[2, 5, 1]",
          resolution: {
            options: [
              { id: "8", label: "8" },
              { id: "3", label: "3" },
              { id: "7", label: "7" },
            ],
            correctId: "8",
            explanation:
              "Standard addition sums every item: 2 + 5 + 1 = 8. This holds for ordinary whole numbers under standard addition.",
            trace: [
              { label: "Sample values", value: "[2, 5, 1]" },
              { label: "Combine with sum()", value: "2 + 5 + 1" },
              { label: "Returned total", value: "8" },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "type-guard-400") {
    const expr =
      firstMatchingLine(
        source,
        /^[ \t]*if \(typeof [\w$]+ !== ['"]string['"]\) return \w+\.sendStatus\(400\)/,
      ) ?? 'if (typeof value !== "string") return res.sendStatus(400)';
    return {
      kind: "choice-scenario",
      variant: "type-guard-400",
      title: "Trace the type check",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt: "What happens when the handler receives this value?",
      hint: 'Check whether typeof matches "string". Only non-string values trigger the early HTTP 400 return.',
      note: BASE_NOTE,
      sampleLabel: "Incoming value",
      scenarios: [
        {
          id: "number",
          label: "42 (number)",
          resolution: {
            options: [
              { id: "status-400", label: "Stops and returns HTTP 400" },
              { id: "continue", label: "Passes check and continues" },
            ],
            correctId: "status-400",
            explanation:
              'typeof 42 is "number", which is not "string", so the early return sends HTTP 400 and skips the remaining handler code.',
            trace: [
              { label: "Incoming value", value: '42 (typeof === "number")' },
              { label: 'Compare !== "string"', value: "true" },
              { label: "Branch taken", value: "Early return HTTP 400" },
            ],
          },
        },
        {
          id: "string",
          label: '"hello" (string)',
          resolution: {
            options: [
              { id: "status-400", label: "Stops and returns HTTP 400" },
              { id: "continue", label: "Passes check and continues" },
            ],
            correctId: "continue",
            explanation:
              'typeof "hello" is "string", so the guard condition is false and execution continues past this line.',
            trace: [
              {
                label: "Incoming value",
                value: '"hello" (typeof === "string")',
              },
              { label: 'Compare !== "string"', value: "false" },
              { label: "Branch taken", value: "Continues past the guard" },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "not-found-404") {
    const guardPattern = /if\s*\(!(\w+)\)\s*return \w+\.status\(404\)\.json\(/;
    const expr =
      firstMatchingLine(source, guardPattern) ??
      "if (!item) return res.status(404).json(...)";
    const guardMatch = guardPattern.exec(source);
    const guardVar = guardMatch?.[1] ?? "item";
    return {
      kind: "choice-scenario",
      variant: "not-found-404",
      title: "Trace the lookup response",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt: "Which response path runs for this lookup result?",
      hint: "An early return sends HTTP 404 when the lookup value is falsy (missing).",
      note: BASE_NOTE,
      sampleLabel: "Lookup result",
      scenarios: [
        {
          id: "missing",
          label: "Missing (null / undefined)",
          resolution: {
            options: [
              { id: "status-404", label: "Returns HTTP 404 JSON" },
              { id: "json", label: "Takes the follow-up JSON response path" },
            ],
            correctId: "status-404",
            explanation: `When ${guardVar} is falsy, !${guardVar} is true and the handler returns HTTP 404 immediately.`,
            trace: [
              { label: "Lookup result", value: "null or undefined (falsy)" },
              { label: `Guard check (!${guardVar})`, value: "true" },
              { label: "Response", value: "Early return HTTP 404 JSON" },
            ],
          },
        },
        {
          id: "found",
          label: "Found ({ id: 1 })",
          resolution: {
            options: [
              { id: "status-404", label: "Returns HTTP 404 JSON" },
              { id: "json", label: "Takes the follow-up JSON response path" },
            ],
            correctId: "json",
            explanation: `When ${guardVar} is truthy, the 404 guard is skipped. This snippet also contains a JSON return, though the exact response payload depends on surrounding code.`,
            trace: [
              { label: "Lookup result", value: "{ id: 1 } (truthy)" },
              { label: `Guard check (!${guardVar})`, value: "false" },
              { label: "Response", value: "Follow-up JSON response path" },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "job-202") {
    const expr =
      matchedLines(source, [
        /status_code\s*=\s*202\b/,
        /return \w+\([^\n]*\bjob_id\s*=/,
      ]) ?? "status_code=202 / return ...(job_id=...)";
    return {
      kind: "choice-scenario",
      variant: "job-202",
      title: "Interpret the HTTP 202 response",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt:
        "When this endpoint returns HTTP 202 with a job_id, what has been established?",
      hint: "HTTP 202 signals acceptance for later processing, not a finished result.",
      note: `${BASE_NOTE} Completion depends on subsequent processing.`,
      sampleLabel: "Response observed",
      scenarios: [
        {
          id: "accepted-response",
          label: "HTTP 202 with job_id",
          resolution: {
            options: [
              {
                id: "accepted",
                label: "Work was accepted with a tracking reference",
              },
              {
                id: "completed",
                label: "Work has already finished",
              },
            ],
            correctId: "accepted",
            explanation:
              "HTTP 202 with a job_id establishes acceptance and gives the caller a reference to check later. Completion depends on subsequent processing.",
            trace: [
              { label: "Response status", value: "HTTP 202 Accepted" },
              { label: "Payload", value: "Includes job_id reference" },
              {
                label: "What is proven",
                value: "Accepted (completion not yet proven)",
              },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "claim-work") {
    const expr =
      matchedLines(source, [
        /\.with_for_update\(/,
        /\.status\s*=\s*["']running["']/,
      ]) ?? 'with_for_update()\njob.status = "running"';
    return {
      kind: "choice-scenario",
      variant: "claim-work",
      title: "Trace the job claim",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line,
      expression: expr,
      prompt: "In this row-locking snippet, what status value is assigned?",
      hint: "Look at the status assignment paired with the with_for_update() lock in the cited lines.",
      note: `${BASE_NOTE} This source cannot confirm row state, ordering, or that any particular job ran.`,
      sampleLabel: "Row state",
      scenarios: [
        {
          id: "claim-row",
          label: "Row-locking snippet",
          resolution: {
            options: [
              { id: "running", label: '"running"' },
              { id: "completed", label: '"completed"' },
            ],
            correctId: "running",
            explanation:
              'The snippet assigns .status = "running" alongside with_for_update(). This pattern check does not confirm the prior row state, ordering on the same object, or that any particular job finished running.',
            trace: [
              { label: "Lock pattern", value: "with_for_update()" },
              { label: "Status assignment", value: '.status = "running"' },
              {
                label: "Evidence boundary",
                value: "Cannot confirm prior state or that a specific job ran",
              },
            ],
          },
        },
      ],
    };
  }

  return undefined;
}

function containsLine(item: LessonEvidenceInput, line: number): boolean {
  const end = item.end_line ?? item.start_line;
  return item.start_line <= line && line <= end;
}

export function selectExecutionExercise(
  evidence: LessonEvidenceInput[],
  parsers: SourceBehaviorParsers,
  focusPath?: string,
  options?: SelectExecutionOptions,
): ExecutionExercise | undefined {
  const focusLine = options?.focusLine;
  const conceptId = options?.conceptId;
  const candidates = focusPath
    ? evidence.filter((item) => item.path === focusPath)
    : evidence;
  const ordered =
    focusLine !== undefined
      ? [...candidates].sort((a, b) => {
          const aHit = containsLine(a, focusLine) ? 0 : 1;
          const bHit = containsLine(b, focusLine) ? 0 : 1;
          if (aHit !== bHit) return aHit - bHit;
          return (
            Math.abs(a.start_line - focusLine) -
            Math.abs(b.start_line - focusLine)
          );
        })
      : candidates;
  for (const item of ordered) {
    const exercise = buildExecutionExercise(item, parsers);
    if (!exercise) continue;
    if (
      conceptId === "comprehensions" &&
      exercise.kind !== "collection-filter"
    ) {
      continue;
    }
    return exercise;
  }
  return undefined;
}
