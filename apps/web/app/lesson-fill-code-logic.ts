import type {
  collectionFilter,
  filterBehavior,
  settingsGate,
  TeachingObservation,
  teachingObservation,
  teachingObservations,
} from "./source-behavior";

export type FillCodeParsers = {
  collectionFilter: typeof collectionFilter;
  filterBehavior: typeof filterBehavior;
  settingsGate: typeof settingsGate;
  teachingObservation: typeof teachingObservation;
  teachingObservations?: typeof teachingObservations;
};

export type LessonEvidenceInput = {
  id: string;
  path: string;
  start_line: number;
  end_line?: number;
  content?: string;
};

export type SelectFillCodeOptions = {
  focusLine?: number;
  conceptId?: string;
};

export type FillCodeInputMode = "choice" | "text";

export type FillCodeNormalizeMode =
  | "exact"
  | "method-name"
  | "status-code"
  | "string-literal";

export type FillCodeVariant =
  | "collection-filter"
  | "settings-gate"
  | "string-normalization"
  | "type-guard-400"
  | "not-found-404"
  | "job-202"
  | "claim-work"
  | "number-total";

export type FillCodeOption = {
  id: string;
  label: string;
  value: string;
};

export type FillCodeExercise = {
  variant: FillCodeVariant;
  inputMode: FillCodeInputMode;
  normalizeMode?: FillCodeNormalizeMode;
  title: string;
  evidenceId: string;
  path: string;
  startLine: number;
  excerptStartLine: number;
  language: "python" | "typescript" | "javascript";
  beforeBlank: string;
  afterBlank: string;
  expectedDisplay: string;
  expectedValue: string;
  acceptedAnswers: string[];
  options?: FillCodeOption[];
  correctOptionId?: string;
  prompt: string;
  inputLabel: string;
  placeholder?: string;
  hint: string;
  explanation: string;
  note: string;
  boundaryNote: string;
  citationLabel: string;
};

export type FillCodeEvaluation = {
  correct: boolean;
  empty?: boolean;
  normalizedInput: string;
  expectedDisplay: string;
  feedback: string;
  filledLine: string;
};

const BASE_NOTE =
  "Checks your answer against the cited source pattern without executing repository code.";

const DEFAULT_BOUNDARY =
  "Grounded only in the parsed excerpt; surrounding behavior and runtime values are not assumed.";

const FILTER_LINE_RE =
  /^\s*return \[([A-Za-z_]\w*) for \1 in ([A-Za-z_]\w*) if (not )?\1\[(['"])([A-Za-z_]\w*)\4\]\]\s*$/;

const STRING_NORM_RE =
  /^[ \t]*return ([\w$]+)\.trim\(\)\.toLowerCase\(\)([ \t]*;?[ \t]*)$/;

const TYPE_GUARD_RE =
  /^[ \t]*(if \(typeof [\w$]+ !== ['"]string['"]\) return \w+\.sendStatus\()(400)(\)[ \t]*;?[ \t]*)$/;

const NOT_FOUND_GUARD_RE =
  /^[ \t]*(if\s*\(!(\w+)\)\s*return \w+\.status\()(404)(\)\.json\([\s\S]*)$/;

const NOT_FOUND_FOLLOWUP_RE = /\breturn\s+\w+\.json\(/;

const JOB_202_DECORATOR_RE = /^([\s\S]*?\bstatus_code\s*=\s*)(202)(\b[\s\S]*)$/;

const JOB_202_RETURN_RE = /\breturn\s+\w+\([^\n]*\bjob_id\s*=/;

const CLAIM_LOCK_RE = /\.with_for_update\(/;

const CLAIM_STATUS_RE =
  /^[ \t]*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.status\s*=\s*)(['"])(running)\2([ \t]*)$/;

const ANY_STATUS_ASSIGN_RE =
  /^[ \t]*[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.status\s*=\s*(['"])([^'"]+)\1[ \t]*$/;

const SUM_LINE_RE = /^[ \t]*return (sum)\(([\w]+)\)[ \t]*$/;

export function fillCodeExerciseKey(exercise: FillCodeExercise): string {
  return `${exercise.evidenceId}:fill:${exercise.variant}:${exercise.startLine}`;
}

export function normalizeFillAnswer(
  raw: string,
  mode: FillCodeNormalizeMode,
): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  if (mode === "status-code") {
    return trimmed;
  }
  if (mode === "method-name") {
    return trimmed.replace(/^\./, "").replace(/\(\)$/, "");
  }
  if (mode === "string-literal") {
    if (
      trimmed.length >= 2 &&
      ((trimmed.startsWith('"') && trimmed.endsWith('"')) ||
        (trimmed.startsWith("'") && trimmed.endsWith("'")))
    ) {
      return trimmed.slice(1, -1);
    }
    return trimmed;
  }
  return trimmed.replace(/\s+/g, " ");
}

function inferLanguage(path: string): "python" | "typescript" | "javascript" {
  const lower = path.toLowerCase();
  if (lower.endsWith(".py")) return "python";
  if (lower.endsWith(".js") || lower.endsWith(".jsx") || lower.endsWith(".mjs"))
    return "javascript";
  return "typescript";
}

function formatCitation(path: string, line: number): string {
  return `${path}:${line}`;
}

/**
 * Splits source into lines while blanking out lines that lie inside
 * C-style block comments, Python triple-quoted strings, or single-line comments.
 * Preserves array length so index === offset from item.start_line.
 */
function maskNonCodeLines(
  source: string,
  language: "python" | "typescript" | "javascript",
): string[] {
  const rawLines = source.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  let inBlockComment = false;
  let tripleQuote: '"""' | "'''" | null = null;

  for (const line of rawLines) {
    const trimmed = line.trim();

    if (inBlockComment) {
      out.push("");
      if (trimmed.includes("*/")) {
        inBlockComment = false;
      }
      continue;
    }

    if (tripleQuote) {
      out.push("");
      const count = line.split(tripleQuote).length - 1;
      if (count % 2 === 1) {
        tripleQuote = null;
      }
      continue;
    }

    if (language === "python") {
      if (trimmed.startsWith("#")) {
        out.push("");
        continue;
      }
      const dqCount = line.split('"""').length - 1;
      const sqCount = line.split("'''").length - 1;
      if (dqCount > 0) {
        out.push("");
        if (dqCount % 2 === 1) tripleQuote = '"""';
        continue;
      }
      if (sqCount > 0) {
        out.push("");
        if (sqCount % 2 === 1) tripleQuote = "'''";
        continue;
      }
    } else {
      if (trimmed.startsWith("//") || trimmed.startsWith("*")) {
        out.push("");
        continue;
      }
      if (trimmed.startsWith("/*")) {
        out.push("");
        if (!trimmed.includes("*/")) {
          inBlockComment = true;
        }
        continue;
      }
      if (trimmed.startsWith("*/")) {
        out.push("");
        continue;
      }
    }

    out.push(line);
  }

  return out;
}

function findMatchingLines(
  lines: string[],
  pattern: RegExp,
): { index: number; line: string; match: RegExpExecArray }[] {
  const matches: { index: number; line: string; match: RegExpExecArray }[] = [];
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (!line) continue;
    const match = pattern.exec(line);
    if (match) {
      matches.push({ index, line, match });
    }
  }
  return matches;
}

function hasUnsafeTrailingComment(
  line: string,
  language: "python" | "typescript" | "javascript",
): boolean {
  // Reject lines with trailing comments outside string literals so we never
  // ignore contradicting inline comments in adversarial excerpts.
  let quote: string | null = null;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quote) {
      if (ch === "\\" && i + 1 < line.length) {
        i++;
      } else if (ch === quote) {
        quote = null;
      }
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
      continue;
    }
    if (language === "python" && ch === "#") return true;
    if (
      language !== "python" &&
      ch === "/" &&
      (line[i + 1] === "/" || line[i + 1] === "*")
    ) {
      return true;
    }
  }
  return false;
}

function buildCollectionFilterFill(
  item: LessonEvidenceInput,
  lines: string[],
  parsers: FillCodeParsers,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(lines, FILTER_LINE_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  const [, loopVar, collection, negatedRaw, quote, field] = hit.match;
  const negated = Boolean(negatedRaw);
  const target = `${negated ? "not " : ""}${loopVar}[${quote}${field}${quote}]`;
  const opposite = `${negated ? "" : "not "}${loopVar}[${quote}${field}${quote}]`;
  const wrongContainer = `${collection}[${quote}${field}${quote}]`;
  const lineText = hit.line.trim();
  const splitToken = ` if ${target}]`;
  const splitAt = lineText.lastIndexOf(splitToken);
  if (splitAt === -1) return undefined;

  const beforeBlank = `${lineText.slice(0, splitAt)} if `;
  const afterBlank = "]";
  const startLine = item.start_line + hit.index;
  const summary = parsers.filterBehavior({ collection, field, negated });

  const options: FillCodeOption[] = negated
    ? [
        { id: "opposite", label: opposite, value: opposite },
        { id: "correct", label: target, value: target },
        { id: "container", label: wrongContainer, value: wrongContainer },
      ]
    : [
        { id: "correct", label: target, value: target },
        { id: "opposite", label: opposite, value: opposite },
        { id: "container", label: wrongContainer, value: wrongContainer },
      ];

  return {
    variant: "collection-filter",
    inputMode: "choice",
    title: "Complete the filter condition",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: "python",
    beforeBlank,
    afterBlank,
    expectedDisplay: target,
    expectedValue: target,
    acceptedAnswers: [target],
    options,
    correctOptionId: "correct",
    prompt: `Choose the condition that matches the filter in ${formatCitation(item.path, startLine)}.`,
    inputLabel: "Filter condition",
    hint: negated
      ? `The cited comprehension checks that "${field}" on each ${loopVar} is falsy using "not".`
      : `The cited comprehension keeps each ${loopVar} when "${field}" is truthy.`,
    explanation: `${summary} Indexing ${collection} instead of ${loopVar} would not test each item in the loop.`,
    note: BASE_NOTE,
    boundaryNote: DEFAULT_BOUNDARY,
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildSettingsGateFill(
  item: LessonEvidenceInput,
  maskedSource: string,
  lines: string[],
  parsers: FillCodeParsers,
): FillCodeExercise | undefined {
  const settings = parsers.settingsGate(maskedSource);
  if (!settings || settings.length < 2) return undefined;

  const guardRe = new RegExp(
    `^[ \\t]*if\\s*\\((!${settings.join("\\s*\\|\\|\\s*!")})\\)`,
  );
  const matches = findMatchingLines(lines, guardRe);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  const lineText = hit.line.trim();
  const firstOpIndex = lineText.indexOf("||");
  if (firstOpIndex === -1) return undefined;

  const beforeBlank = lineText.slice(0, firstOpIndex);
  const afterBlank = lineText.slice(firstOpIndex + 2);
  const startLine = item.start_line + hit.index;

  return {
    variant: "settings-gate",
    inputMode: "choice",
    title: "Complete the settings guard",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: inferLanguage(item.path),
    beforeBlank,
    afterBlank,
    expectedDisplay: "||",
    expectedValue: "||",
    acceptedAnswers: ["||"],
    options: [
      { id: "and", label: "&& (all must be missing)", value: "&&" },
      { id: "or", label: "|| (any missing triggers error)", value: "||" },
      { id: "eq", label: "=== (equality check)", value: "===" },
    ],
    correctOptionId: "or",
    prompt:
      "Which operator stops execution as soon as any checked setting is missing?",
    inputLabel: "Guard operator",
    hint: "An early-return guard should trigger when the first setting OR the next setting is missing.",
    explanation: `The guard uses || so that if any of ${settings.join(", ")} is missing, it returns an error before the try { ... await fetch(...) } block.`,
    note: BASE_NOTE,
    boundaryNote:
      "Passing this guard enters the try block containing await fetch(...); it does not confirm external delivery.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildStringNormFill(
  item: LessonEvidenceInput,
  lines: string[],
): FillCodeExercise | undefined {
  const matches = findMatchingLines(lines, STRING_NORM_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  const [, variableName, trailing] = hit.match;
  const startLine = item.start_line + hit.index;
  const semicolon = trailing.includes(";") ? ";" : "";

  return {
    variant: "string-normalization",
    inputMode: "text",
    normalizeMode: "method-name",
    title: "Complete the label cleanup",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: inferLanguage(item.path),
    beforeBlank: `return ${variableName}.trim().`,
    afterBlank: semicolon,
    expectedDisplay: "toLowerCase()",
    expectedValue: "toLowerCase()",
    acceptedAnswers: ["toLowerCase"],
    prompt:
      "Type the JavaScript/TypeScript string method called after .trim() to normalize letter casing.",
    inputLabel: "String method name",
    placeholder: "e.g. methodName()",
    hint: "Outer whitespace is removed with .trim(); the next method converts letters to lowercase (camelCase).",
    explanation:
      "The cited line chains .trim().toLowerCase() so leading and trailing spaces are removed first and uppercase letters become lowercase. Interior whitespace is kept.",
    note: BASE_NOTE,
    boundaryNote: DEFAULT_BOUNDARY,
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildTypeGuardFill(
  item: LessonEvidenceInput,
  lines: string[],
  language: "python" | "typescript" | "javascript",
): FillCodeExercise | undefined {
  const matches = findMatchingLines(lines, TYPE_GUARD_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (hasUnsafeTrailingComment(hit.line, language)) return undefined;
  const [, before, statusCode, after] = hit.match;
  const startLine = item.start_line + hit.index;

  return {
    variant: "type-guard-400",
    inputMode: "text",
    normalizeMode: "status-code",
    title: "Complete the type-guard status code",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language,
    beforeBlank: before,
    afterBlank: after.trimEnd(),
    expectedDisplay: statusCode,
    expectedValue: statusCode,
    acceptedAnswers: [statusCode],
    prompt: 'Enter the HTTP status code returned when typeof is not "string".',
    inputLabel: "HTTP status code",
    placeholder: "3-digit code",
    hint: "This guard rejects an invalid input type with the standard Bad Request status code.",
    explanation:
      'When typeof does not equal "string", the early return sends HTTP 400 and skips the remaining handler code.',
    note: BASE_NOTE,
    boundaryNote:
      "This excerpt only establishes the early return for non-string values; later handler behavior is outside this line.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildNotFoundFill(
  item: LessonEvidenceInput,
  maskedSource: string,
  lines: string[],
  language: "python" | "typescript" | "javascript",
): FillCodeExercise | undefined {
  if (!NOT_FOUND_FOLLOWUP_RE.test(maskedSource)) return undefined;
  const matches = findMatchingLines(lines, NOT_FOUND_GUARD_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (hasUnsafeTrailingComment(hit.line, language)) return undefined;
  const [, before, guardVar, statusCode, after] = hit.match;
  const startLine = item.start_line + hit.index;

  return {
    variant: "not-found-404",
    inputMode: "text",
    normalizeMode: "status-code",
    title: "Complete the missing-item status code",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language,
    beforeBlank: before,
    afterBlank: after.trimEnd(),
    expectedDisplay: statusCode,
    expectedValue: statusCode,
    acceptedAnswers: [statusCode],
    prompt: `Enter the HTTP status code returned when !${guardVar} is true.`,
    inputLabel: "HTTP status code",
    placeholder: "3-digit code",
    hint: "Use the standard HTTP status code for a resource that was not found.",
    explanation: `When ${guardVar} is falsy, !${guardVar} triggers an early return with HTTP 404. The follow-up JSON response path runs otherwise.`,
    note: BASE_NOTE,
    boundaryNote:
      "The exact JSON payload for the non-404 path depends on surrounding code not assumed here.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildJob202Fill(
  item: LessonEvidenceInput,
  maskedSource: string,
  lines: string[],
): FillCodeExercise | undefined {
  if (!JOB_202_RETURN_RE.test(maskedSource)) return undefined;
  const anyStatusMatches = findMatchingLines(lines, /\bstatus_code\s*=\s*\d+/);
  const matches = findMatchingLines(lines, JOB_202_DECORATOR_RE);
  if (matches.length !== 1 || anyStatusMatches.length !== 1) return undefined;
  const hit = matches[0];
  if (hasUnsafeTrailingComment(hit.line, "python")) return undefined;
  const [, before, statusCode, after] = hit.match;
  const startLine = item.start_line + hit.index;

  return {
    variant: "job-202",
    inputMode: "choice",
    title: "Complete the accepted-job status code",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: "python",
    beforeBlank: before.trimStart(),
    afterBlank: after.trimEnd(),
    expectedDisplay: statusCode,
    expectedValue: statusCode,
    acceptedAnswers: [statusCode],
    options: [
      { id: "200", label: "200 (OK — completed)", value: "200" },
      { id: "202", label: "202 (Accepted for later processing)", value: "202" },
      { id: "404", label: "404 (Not Found)", value: "404" },
    ],
    correctOptionId: "202",
    prompt:
      "Which HTTP status code matches an endpoint returning a job_id for later processing?",
    inputLabel: "HTTP status code",
    hint: "HTTP 202 signals that work has been accepted, not that it has already finished.",
    explanation:
      "The cited decorator sets status_code=202 alongside a return value containing job_id=. This establishes acceptance with a tracking reference.",
    note: BASE_NOTE,
    boundaryNote:
      "HTTP 202 does not prove the job finished; completion depends on subsequent processing.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildClaimWorkFill(
  item: LessonEvidenceInput,
  maskedSource: string,
  lines: string[],
): FillCodeExercise | undefined {
  if (!CLAIM_LOCK_RE.test(maskedSource)) return undefined;
  const allStatusAssigns = findMatchingLines(lines, ANY_STATUS_ASSIGN_RE);
  const matches = findMatchingLines(lines, CLAIM_STATUS_RE);
  if (matches.length !== 1 || allStatusAssigns.length !== 1) return undefined;
  const hit = matches[0];
  if (hasUnsafeTrailingComment(hit.line, "python")) return undefined;
  const [, before, quote, value, after] = hit.match;
  const startLine = item.start_line + hit.index;
  const display = `${quote}${value}${quote}`;

  return {
    variant: "claim-work",
    inputMode: "text",
    normalizeMode: "string-literal",
    title: "Complete the claimed job status",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: "python",
    beforeBlank: before.trimStart(),
    afterBlank: after.trimEnd(),
    expectedDisplay: display,
    expectedValue: display,
    acceptedAnswers: [value],
    prompt:
      "Enter the status string assigned in this row-locking snippet (quotes optional).",
    inputLabel: "Assigned status value",
    placeholder: 'e.g. "status"',
    hint: "Look at the word assigned to .status alongside with_for_update() in the cited snippet.",
    explanation: `The cited line assigns .status = ${display} in a snippet containing with_for_update().`,
    note: BASE_NOTE,
    boundaryNote:
      "This pattern check cannot confirm prior row state, ordering on the same object, or that any particular job ran.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildNumberTotalFill(
  item: LessonEvidenceInput,
  lines: string[],
): FillCodeExercise | undefined {
  const matches = findMatchingLines(lines, SUM_LINE_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  const [, fnName, collection] = hit.match;
  const startLine = item.start_line + hit.index;

  return {
    variant: "number-total",
    inputMode: "choice",
    title: "Complete the total reduction",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language: "python",
    beforeBlank: "return ",
    afterBlank: `(${collection})`,
    expectedDisplay: fnName,
    expectedValue: fnName,
    acceptedAnswers: [fnName],
    options: [
      { id: "len", label: "len (count items)", value: "len" },
      { id: "sum", label: "sum (add values together)", value: "sum" },
      { id: "max", label: "max (largest item only)", value: "max" },
    ],
    correctOptionId: "sum",
    prompt: `Which built-in combines all values in ${collection} into a single total?`,
    inputLabel: "Built-in function",
    hint: "Choose the function that adds numbers together rather than counting items or picking one extreme value.",
    explanation: `The cited line calls sum(${collection}) to reduce the sequence into one total under standard addition.`,
    note: BASE_NOTE,
    boundaryNote:
      "Assumes ordinary whole numbers and standard addition; behavior for unexpected inputs depends on the resolved implementation.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildFromObservation(
  item: LessonEvidenceInput,
  maskedSource: string,
  lines: string[],
  observation: TeachingObservation,
  language: "python" | "typescript" | "javascript",
): FillCodeExercise | undefined {
  if (observation.kind === "string-normalization") {
    return buildStringNormFill(item, lines);
  }
  if (observation.kind === "type-guard-400") {
    return buildTypeGuardFill(item, lines, language);
  }
  if (observation.kind === "not-found-404") {
    return buildNotFoundFill(item, maskedSource, lines, language);
  }
  if (observation.kind === "job-202") {
    return buildJob202Fill(item, maskedSource, lines);
  }
  if (observation.kind === "claim-work") {
    return buildClaimWorkFill(item, maskedSource, lines);
  }
  if (observation.kind === "number-total") {
    return buildNumberTotalFill(item, lines);
  }
  return undefined;
}

export function buildFillCodeExercise(
  item: LessonEvidenceInput,
  parsers: FillCodeParsers,
): FillCodeExercise | undefined {
  const source = item.content ?? "";
  if (!source.trim()) return undefined;

  const language = inferLanguage(item.path);
  const lines = maskNonCodeLines(source, language);
  const maskedSource = lines.join("\n");
  if (!maskedSource.trim()) return undefined;

  if (language === "python") {
    const filter = parsers.collectionFilter(maskedSource);
    if (filter) {
      const exercise = buildCollectionFilterFill(item, lines, parsers);
      if (exercise) return exercise;
    }
  }

  const gate = buildSettingsGateFill(item, maskedSource, lines, parsers);
  if (gate) return gate;

  const observations: TeachingObservation[] = parsers.teachingObservations
    ? parsers.teachingObservations(maskedSource)
    : (() => {
        const single = parsers.teachingObservation(maskedSource);
        return single ? [single] : [];
      })();

  for (const observation of observations) {
    const exercise = buildFromObservation(
      item,
      maskedSource,
      lines,
      observation,
      language,
    );
    if (exercise) return exercise;
  }

  return undefined;
}

export function evaluateFillCodeChoice(
  exercise: FillCodeExercise,
  optionId: string,
): FillCodeEvaluation {
  const selected = exercise.options?.find((opt) => opt.id === optionId);
  if (!selected) {
    return {
      correct: false,
      empty: true,
      normalizedInput: "",
      expectedDisplay: exercise.expectedDisplay,
      feedback: "Select one of the choices to check your answer.",
      filledLine: `${exercise.beforeBlank}___${exercise.afterBlank}`,
    };
  }
  const correct = optionId === exercise.correctOptionId;
  return {
    correct,
    normalizedInput: selected.value,
    expectedDisplay: exercise.expectedDisplay,
    feedback: correct
      ? `Correct. ${exercise.explanation}`
      : `Not quite. Expected ${exercise.expectedDisplay}. ${exercise.explanation}`,
    filledLine: `${exercise.beforeBlank}${selected.value}${exercise.afterBlank}`,
  };
}

export function evaluateFillCodeText(
  exercise: FillCodeExercise,
  rawInput: string,
): FillCodeEvaluation {
  const mode = exercise.normalizeMode ?? "exact";
  const normalizedInput = normalizeFillAnswer(rawInput, mode);
  if (!normalizedInput) {
    return {
      correct: false,
      empty: true,
      normalizedInput: "",
      expectedDisplay: exercise.expectedDisplay,
      feedback: "Enter an answer before checking.",
      filledLine: `${exercise.beforeBlank}___${exercise.afterBlank}`,
    };
  }

  const normalizedAccepted = exercise.acceptedAnswers.map((answer) =>
    normalizeFillAnswer(answer, mode),
  );
  const correct = normalizedAccepted.includes(normalizedInput);

  return {
    correct,
    normalizedInput,
    expectedDisplay: exercise.expectedDisplay,
    feedback: correct
      ? `Correct. ${exercise.explanation}`
      : `Not quite. Expected ${exercise.expectedDisplay}. ${exercise.explanation}`,
    filledLine: `${exercise.beforeBlank}${correct ? exercise.expectedValue : rawInput.trim()}${exercise.afterBlank}`,
  };
}

function containsLine(item: LessonEvidenceInput, line: number): boolean {
  const end = item.end_line ?? item.start_line;
  return item.start_line <= line && line <= end;
}

export function selectFillCodeExercise(
  evidence: LessonEvidenceInput[],
  parsers: FillCodeParsers,
  focusPath?: string,
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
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
    const exercise = buildFillCodeExercise(item, parsers);
    if (!exercise) continue;
    if (
      conceptId === "comprehensions" &&
      exercise.variant !== "collection-filter"
    ) {
      continue;
    }
    return exercise;
  }

  return undefined;
}
