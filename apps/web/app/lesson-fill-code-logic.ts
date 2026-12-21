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

export type SupportedLanguage = "python" | "typescript" | "javascript";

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
  language: SupportedLanguage;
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
  /^[ \t]*(if\s*\(!([A-Za-z_]\w*)\)\s*return ([A-Za-z_]\w*)\.status\()(404)(\)\.json\([^)\n]*\)[ \t]*;?[ \t]*)$/;

const NOT_FOUND_RETURN_RE = /^[ \t]*return ([A-Za-z_]\w*)\.json\(/;

const JOB_202_DECORATOR_RE =
  /^([ \t]*@[A-Za-z_]\w*\.(?:get|post|put|patch|delete)\([^\n]*\bstatus_code\s*=\s*)(202)(\b[^\n]*)$/;

const JOB_ANY_STATUS_RE = /\bstatus_code\s*=\s*\d+/;

const JOB_202_RETURN_RE = /\breturn\s+[A-Za-z_]\w*\([^\n]*\bjob_id\s*=/;

const PY_DEF_RE = /^([ \t]*)(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(/;

const PY_CLASS_RE = /^([ \t]*)class\s+[A-Za-z_]\w*/;

const PY_DECORATOR_RE = /^[ \t]*@[A-Za-z_]/;

const CLAIM_LOCK_ASSIGN_RE =
  /^([ \t]*)([A-Za-z_]\w*)\s*=\s*[^\n]*\.with_for_update\(/;

const CLAIM_STATUS_RE =
  /^([ \t]*)(([A-Za-z_]\w*)\.status\s*=\s*)(['"])(running)\4([ \t]*)$/;

const ANY_STATUS_ASSIGN_RE = /[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.status\s*=(?!=)/;

const SUM_LINE_RE = /^[ \t]*return (sum)\(([A-Za-z_]\w*)\)[ \t]*$/;

const JS_FUNC_BOUNDARY_RE =
  /\b(?:async\s+)?function\b|=>\s*\{|\bclass\s+[A-Za-z_$]/;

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

/**
 * Returns the supported language for a file path, or undefined if the
 * extension is not supported for deterministic fill-in-code parsing.
 */
export function inferLanguage(path: string): SupportedLanguage | undefined {
  const lower = path.trim().toLowerCase();
  if (lower.endsWith(".py")) return "python";
  if (
    lower.endsWith(".ts") ||
    lower.endsWith(".tsx") ||
    lower.endsWith(".mts") ||
    lower.endsWith(".cts")
  ) {
    return "typescript";
  }
  if (
    lower.endsWith(".js") ||
    lower.endsWith(".jsx") ||
    lower.endsWith(".mjs") ||
    lower.endsWith(".cjs")
  ) {
    return "javascript";
  }
  return undefined;
}

function formatCitation(path: string, line: number): string {
  return `${path}:${line}`;
}

type MaskedSource = {
  lines: string[];
  codeOnlyLines: string[];
  hasComment: boolean[];
  ambiguous: boolean;
};

/**
 * Character-level state-machine lexer that masks comments, multiline
 * template literals (JS/TS), and triple-quoted strings (Python) while
 * preserving exact line indices (1 newline in -> 1 newline out).
 *
 * Also emits `codeOnlyLines` where the contents inside single-line quoted
 * strings are blanked with spaces so structural regexes (e.g. `with_for_update(`,
 * `status_code=`, `await fetch(`, `return Handle(job_id=`) cannot match decoys
 * inside string literals.
 *
 * Sets `ambiguous: true` when it encounters unterminated strings/comments
 * or nested JS template interpolations (`${...}`) so callers conservatively
 * decline to generate an exercise.
 */
export function maskNonCodeLines(
  source: string,
  language: SupportedLanguage,
): MaskedSource {
  const normalized = source.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const chars: string[] = [];
  const codeOnlyChars: string[] = [];
  const hasComment: boolean[] = [false];
  let lineIndex = 0;
  let ambiguous = false;

  const markComment = () => {
    hasComment[lineIndex] = true;
  };
  const pushChar = (ch: string, codeCh = ch) => {
    chars.push(ch);
    codeOnlyChars.push(codeCh);
  };
  const pushNewline = () => {
    chars.push("\n");
    codeOnlyChars.push("\n");
    lineIndex++;
    hasComment[lineIndex] = false;
  };

  if (language === "python") {
    type PyState =
      | "code"
      | "lineComment"
      | "singleQuote"
      | "doubleQuote"
      | "tripleSingle"
      | "tripleDouble";
    let state: PyState = "code";

    for (let i = 0; i < normalized.length; i++) {
      const ch = normalized[i];
      const next3 = normalized.slice(i, i + 3);

      if (state === "lineComment") {
        if (ch === "\n") {
          state = "code";
          pushNewline();
        } else {
          pushChar(" ");
        }
        continue;
      }

      if (state === "tripleDouble" || state === "tripleSingle") {
        const delim = state === "tripleDouble" ? '"""' : "'''";
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          pushChar(" ");
          if (escaped === "\n") {
            pushNewline();
          } else {
            pushChar(" ");
          }
          i++;
          continue;
        }
        if (next3 === delim) {
          pushChar(" ");
          pushChar(" ");
          pushChar(" ");
          i += 2;
          state = "code";
          continue;
        }
        if (ch === "\n") {
          pushNewline();
        } else {
          pushChar(" ");
        }
        continue;
      }

      if (state === "singleQuote" || state === "doubleQuote") {
        const quote = state === "singleQuote" ? "'" : '"';
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          pushChar(ch, " ");
          if (escaped === "\n") {
            // Line continuation inside Python string is ambiguous for single-line patterns.
            ambiguous = true;
            pushNewline();
          } else {
            pushChar(escaped, " ");
          }
          i++;
          continue;
        }
        if (ch === "\n") {
          ambiguous = true;
          state = "code";
          pushNewline();
          continue;
        }
        if (ch === quote) {
          pushChar(ch, ch);
          state = "code";
        } else {
          pushChar(ch, " ");
        }
        continue;
      }

      // state === "code"
      if (ch === "#") {
        markComment();
        state = "lineComment";
        pushChar(" ");
        continue;
      }
      if (next3 === '"""') {
        markComment();
        state = "tripleDouble";
        pushChar(" ");
        pushChar(" ");
        pushChar(" ");
        i += 2;
        continue;
      }
      if (next3 === "'''") {
        markComment();
        state = "tripleSingle";
        pushChar(" ");
        pushChar(" ");
        pushChar(" ");
        i += 2;
        continue;
      }
      if (ch === '"') {
        state = "doubleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "'") {
        state = "singleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "\n") {
        pushNewline();
      } else {
        pushChar(ch);
      }
    }

    if (state !== "code" && state !== "lineComment") {
      ambiguous = true;
    }
  } else {
    // JavaScript / TypeScript
    type JsState =
      | "code"
      | "lineComment"
      | "blockComment"
      | "singleQuote"
      | "doubleQuote"
      | "template";
    let state: JsState = "code";

    for (let i = 0; i < normalized.length; i++) {
      const ch = normalized[i];
      const next = normalized[i + 1];

      if (state === "lineComment") {
        if (ch === "\n") {
          state = "code";
          pushNewline();
        } else {
          pushChar(" ");
        }
        continue;
      }

      if (state === "blockComment") {
        if (ch === "*" && next === "/") {
          markComment();
          pushChar(" ");
          pushChar(" ");
          i++;
          state = "code";
          continue;
        }
        if (ch === "\n") {
          pushNewline();
        } else {
          markComment();
          pushChar(" ");
        }
        continue;
      }

      if (state === "template") {
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          pushChar(" ");
          if (escaped === "\n") {
            pushNewline();
          } else {
            pushChar(" ");
          }
          i++;
          continue;
        }
        if (ch === "$" && next === "{") {
          // Template interpolations can nest quotes/braces/templates arbitrarily.
          ambiguous = true;
          pushChar(" ");
          pushChar(" ");
          i++;
          continue;
        }
        if (ch === "`") {
          pushChar(" ");
          state = "code";
          continue;
        }
        if (ch === "\n") {
          pushNewline();
        } else {
          pushChar(" ");
        }
        continue;
      }

      if (state === "singleQuote" || state === "doubleQuote") {
        const quote = state === "singleQuote" ? "'" : '"';
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          pushChar(ch, " ");
          if (escaped === "\n") {
            ambiguous = true;
            pushNewline();
          } else {
            pushChar(escaped, " ");
          }
          i++;
          continue;
        }
        if (ch === "\n") {
          ambiguous = true;
          state = "code";
          pushNewline();
          continue;
        }
        if (ch === quote) {
          pushChar(ch, ch);
          state = "code";
        } else {
          pushChar(ch, " ");
        }
        continue;
      }

      // state === "code"
      if (ch === "/" && next === "/") {
        markComment();
        state = "lineComment";
        pushChar(" ");
        pushChar(" ");
        i++;
        continue;
      }
      if (ch === "/" && next === "*") {
        markComment();
        state = "blockComment";
        pushChar(" ");
        pushChar(" ");
        i++;
        continue;
      }
      if (ch === "`") {
        markComment();
        state = "template";
        pushChar(" ");
        continue;
      }
      if (ch === '"') {
        state = "doubleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "'") {
        state = "singleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "\n") {
        pushNewline();
      } else {
        pushChar(ch);
      }
    }

    if (state !== "code" && state !== "lineComment") {
      ambiguous = true;
    }
  }

  return {
    lines: chars.join("").split("\n"),
    codeOnlyLines: codeOnlyChars.join("").split("\n"),
    hasComment,
    ambiguous,
  };
}

function findMatchingLines(
  lines: string[],
  pattern: RegExp,
): { index: number; line: string; match: RegExpExecArray }[] {
  const matches: { index: number; line: string; match: RegExpExecArray }[] = [];
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    if (!line.trim()) continue;
    const match = pattern.exec(line);
    if (match) {
      matches.push({ index, line, match });
    }
  }
  return matches;
}

function lineIndent(line: string): number {
  let count = 0;
  for (const ch of line) {
    if (ch === " ") count++;
    else if (ch === "\t") count += 4;
    else break;
  }
  return count;
}

function buildCollectionFilterFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
  parsers: FillCodeParsers,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(masked.lines, FILTER_LINE_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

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
    prompt: `Choose the condition that keeps each ${loopVar} in ${collection} when "${field}" is ${negated ? "falsy" : "truthy"}.`,
    inputLabel: "Filter condition",
    hint: negated
      ? `Apply Python's negation keyword before testing "${field}" on the loop variable ${loopVar}.`
      : `Test "${field}" directly on the loop variable ${loopVar}, not on the collection ${collection}.`,
    explanation: `${summary} Indexing ${collection} instead of ${loopVar} would not test each item in the loop.`,
    note: BASE_NOTE,
    boundaryNote: DEFAULT_BOUNDARY,
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildSettingsGateFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
  maskedSource: string,
  parsers: FillCodeParsers,
  language: SupportedLanguage,
): FillCodeExercise | undefined {
  const settings = parsers.settingsGate(maskedSource);
  if (!settings || settings.length < 2) return undefined;

  // Verify `await fetch(` occurs in actual code, not inside a string literal decoy.
  const codeOnlySource = masked.codeOnlyLines.join("\n");
  if (!/\bawait\s+fetch\s*\(/.test(codeOnlySource)) return undefined;

  const guardRe = new RegExp(
    `^[ \\t]*if\\s*\\((!${settings.join("\\s*\\|\\|\\s*!")})\\)`,
  );
  const matches = findMatchingLines(masked.lines, guardRe);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

  const lineText = hit.line.trim();
  const startLine = item.start_line + hit.index;

  // For 2 settings, blank the single operator between them (no leaked || anywhere).
  if (settings.length === 2) {
    const firstOpIndex = lineText.indexOf("||");
    if (firstOpIndex === -1) return undefined;
    const beforeBlank = lineText.slice(0, firstOpIndex);
    const afterBlank = lineText.slice(firstOpIndex + 2);
    if (afterBlank.includes("||") || beforeBlank.includes("||")) {
      return undefined;
    }

    return {
      variant: "settings-gate",
      inputMode: "choice",
      title: "Complete the settings guard",
      evidenceId: item.id,
      path: item.path,
      startLine,
      excerptStartLine: item.start_line,
      language,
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
      hint: "Choose the short-circuiting operator that evaluates to true when even one setting is absent.",
      explanation: `The guard uses || so that if any of ${settings.join(", ")} is missing, it returns an error before the try { ... await fetch(...) } block.`,
      note: BASE_NOTE,
      boundaryNote:
        "Passing this guard enters the try block containing await fetch(...); it does not confirm external delivery.",
      citationLabel: formatCitation(item.path, startLine),
    };
  }

  // For 3+ settings, blank the entire condition expression so no sibling || leaks the answer.
  const openParen = lineText.indexOf("(");
  const closeParen = lineText.indexOf(")", openParen);
  if (openParen === -1 || closeParen === -1) return undefined;

  const fullOr = settings.map((s) => `!${s}`).join(" || ");
  const fullAnd = settings.map((s) => `!${s}`).join(" && ");
  const fullPresent = settings.join(" || ");

  return {
    variant: "settings-gate",
    inputMode: "choice",
    title: "Complete the settings guard",
    evidenceId: item.id,
    path: item.path,
    startLine,
    excerptStartLine: item.start_line,
    language,
    beforeBlank: lineText.slice(0, openParen + 1),
    afterBlank: lineText.slice(closeParen),
    expectedDisplay: fullOr,
    expectedValue: fullOr,
    acceptedAnswers: [fullOr],
    options: [
      { id: "and", label: fullAnd, value: fullAnd },
      { id: "or", label: fullOr, value: fullOr },
      { id: "present", label: fullPresent, value: fullPresent },
    ],
    correctOptionId: "or",
    prompt: `Choose the guard condition that stops execution if any of ${settings.join(", ")} is missing.`,
    inputLabel: "Guard condition",
    hint: "Each setting must be negated, and the condition should trigger when even one is absent.",
    explanation: `The guard uses ${fullOr} so that any missing setting returns an error before the try { ... await fetch(...) } block.`,
    note: BASE_NOTE,
    boundaryNote:
      "Passing this guard enters the try block containing await fetch(...); it does not confirm external delivery.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildStringNormFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
  language: SupportedLanguage,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(masked.lines, STRING_NORM_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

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
    language,
    beforeBlank: `return ${variableName}.trim().`,
    afterBlank: semicolon,
    expectedDisplay: "toLowerCase()",
    expectedValue: "toLowerCase()",
    acceptedAnswers: ["toLowerCase"],
    prompt:
      "Type the string method called after .trim() to convert letters to lowercase (exact casing required).",
    inputLabel: "String method name",
    placeholder: "e.g. methodName()",
    hint: "Use standard JavaScript camelCase for the method that turns uppercase letters into lowercase.",
    explanation:
      "The cited line chains .trim().toLowerCase() so leading and trailing spaces are removed first and uppercase letters become lowercase. Interior whitespace is kept.",
    note: BASE_NOTE,
    boundaryNote: DEFAULT_BOUNDARY,
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildTypeGuardFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
  language: SupportedLanguage,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(masked.lines, TYPE_GUARD_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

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
    prompt:
      'Enter the HTTP status code returned for a Bad Request when typeof is not "string".',
    inputLabel: "HTTP status code",
    placeholder: "3-digit code",
    hint: "Use the standard 4xx client-error status code for a malformed or invalid request.",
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
  masked: MaskedSource,
  language: SupportedLanguage,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(masked.lines, NOT_FOUND_GUARD_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

  const [, before, guardVar, resVar, statusCode, after] = hit.match;

  // Verify a follow-up `return <resVar>.json(` exists AFTER the guard in the same block scope.
  let braceDepth = 0;
  let hasSameScopeFollowup = false;
  for (let i = hit.index + 1; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (JS_FUNC_BOUNDARY_RE.test(line)) break;
    const opens = (line.match(/\{/g) ?? []).length;
    const closes = (line.match(/\}/g) ?? []).length;
    if (braceDepth - closes < 0) break;
    const retMatch = NOT_FOUND_RETURN_RE.exec(line);
    if (retMatch && retMatch[1] === resVar && braceDepth === 0) {
      hasSameScopeFollowup = true;
      break;
    }
    braceDepth += opens - closes;
  }
  if (!hasSameScopeFollowup) return undefined;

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
    prompt: `Enter the HTTP status code returned for a missing resource when !${guardVar} is true.`,
    inputLabel: "HTTP status code",
    placeholder: "3-digit code",
    hint: "Use the standard 4xx HTTP status code meaning the requested resource was not found.",
    explanation: `When ${guardVar} is falsy, !${guardVar} triggers an early return with HTTP 404. A follow-up ${resVar}.json(...) return appears later in the same scope.`,
    note: BASE_NOTE,
    boundaryNote:
      "The exact JSON payload for the non-404 path depends on surrounding code not assumed here.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildJob202Fill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
): FillCodeExercise | undefined {
  // Match status_code= against codeOnlyLines so path strings like '/status_code=202' never trigger.
  const anyStatusMatches = findMatchingLines(
    masked.codeOnlyLines,
    JOB_ANY_STATUS_RE,
  );
  const decoratorCodeMatches = findMatchingLines(
    masked.codeOnlyLines,
    JOB_202_DECORATOR_RE,
  );
  if (decoratorCodeMatches.length !== 1 || anyStatusMatches.length !== 1) {
    return undefined;
  }
  const hitIndex = decoratorCodeMatches[0].index;
  if (masked.hasComment[hitIndex]) return undefined;
  const origMatch = JOB_202_DECORATOR_RE.exec(masked.lines[hitIndex]);
  if (!origMatch) return undefined;

  // Verify decorator directly attaches to a `def` line at the same indent level,
  // and `return ...(job_id=...)` lives directly inside THAT function's body
  // (ignoring any nested `def` / `class` scopes).
  const decIndent = lineIndent(masked.codeOnlyLines[hitIndex]);
  let defIndex = -1;
  for (let i = hitIndex + 1; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (lineIndent(line) !== decIndent) return undefined;
    if (PY_DECORATOR_RE.test(line)) continue;
    if (PY_DEF_RE.test(line)) {
      defIndex = i;
      break;
    }
    return undefined;
  }
  if (defIndex === -1) return undefined;

  let hasScopedReturn = false;
  let nestedDefIndent: number | undefined;
  for (let i = defIndex + 1; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    const indent = lineIndent(line);
    if (indent <= decIndent) break;

    if (nestedDefIndent !== undefined) {
      if (indent > nestedDefIndent) continue;
      nestedDefIndent = undefined;
    }

    if (PY_DEF_RE.test(line) || PY_CLASS_RE.test(line)) {
      nestedDefIndent = indent;
      continue;
    }

    if (JOB_202_RETURN_RE.test(line) && !masked.hasComment[i]) {
      hasScopedReturn = true;
      break;
    }
  }
  if (!hasScopedReturn) return undefined;

  const [, before, statusCode, after] = origMatch;
  const startLine = item.start_line + hitIndex;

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
    hint: "Choose the 2xx code defined for requests accepted for asynchronous processing rather than immediately completed.",
    explanation:
      "The cited route decorator sets status_code=202 directly above a function returning job_id=. This establishes acceptance with a tracking reference.",
    note: BASE_NOTE,
    boundaryNote:
      "HTTP 202 does not prove the job finished; completion depends on subsequent processing.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildClaimWorkFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
): FillCodeExercise | undefined {
  // Match lock and additional `.status =` assignments against codeOnlyLines so
  // string literals like `job = "call query.with_for_update() first"` and
  // non-string RHS assignments like `job.status = next_status` are handled safely.
  const lockMatches = findMatchingLines(
    masked.codeOnlyLines,
    CLAIM_LOCK_ASSIGN_RE,
  );
  const allStatusAssigns = findMatchingLines(
    masked.codeOnlyLines,
    ANY_STATUS_ASSIGN_RE,
  );
  const statusMatches = findMatchingLines(masked.lines, CLAIM_STATUS_RE);
  if (
    lockMatches.length !== 1 ||
    statusMatches.length !== 1 ||
    allStatusAssigns.length !== 1
  ) {
    return undefined;
  }

  const lockHit = lockMatches[0];
  const statusHit = statusMatches[0];
  if (masked.hasComment[lockHit.index] || masked.hasComment[statusHit.index]) {
    return undefined;
  }

  const [, , lockedVar] = lockHit.match;
  const [, , before, statusVar, quote, value, after] = statusHit.match;

  // Enforce exact same object, ordering (status after lock), same block indent,
  // and no intervening def/class or dedent.
  if (lockedVar !== statusVar || statusHit.index <= lockHit.index) {
    return undefined;
  }
  const lockIndent = lineIndent(lockHit.line);
  const statusIndent = lineIndent(statusHit.line);
  if (statusIndent !== lockIndent) {
    return undefined;
  }
  for (let i = lockHit.index + 1; i < statusHit.index; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (lineIndent(line) < lockIndent) return undefined;
    if (PY_DEF_RE.test(line) || PY_CLASS_RE.test(line)) return undefined;
  }

  const startLine = item.start_line + statusHit.index;
  const display = `${quote}${value}${quote}`;
  const pending = `${quote}pending${quote}`;
  const completed = `${quote}completed${quote}`;

  return {
    variant: "claim-work",
    inputMode: "choice",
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
    acceptedAnswers: [display],
    options: [
      { id: "pending", label: `${pending} (waiting)`, value: pending },
      { id: "running", label: `${display} (in progress)`, value: display },
      { id: "completed", label: `${completed} (finished)`, value: completed },
    ],
    correctOptionId: "running",
    prompt: `Which status literal marks the locked row "${lockedVar}" as in progress?`,
    inputLabel: "Assigned status literal",
    hint: "Claiming a row transitions it to active execution rather than waiting or finished.",
    explanation: `The cited snippet assigns ${statusVar}.status = ${display} after locking ${lockedVar} with with_for_update().`,
    note: BASE_NOTE,
    boundaryNote:
      "This pattern check cannot confirm prior row state, concurrency guarantees, or that any particular job finished running.",
    citationLabel: formatCitation(item.path, startLine),
  };
}

function buildNumberTotalFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
): FillCodeExercise | undefined {
  const matches = findMatchingLines(masked.lines, SUM_LINE_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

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

function collectCandidateExercises(
  item: LessonEvidenceInput,
  parsers: FillCodeParsers,
): FillCodeExercise[] {
  const source = item.content ?? "";
  if (!source.trim()) return [];

  const language = inferLanguage(item.path);
  if (!language) return [];

  const masked = maskNonCodeLines(source, language);
  if (masked.ambiguous) return [];

  const maskedSource = masked.lines.join("\n");
  if (!maskedSource.trim()) return [];

  const candidates: FillCodeExercise[] = [];
  const seenVariants = new Set<FillCodeVariant>();
  const pushUnique = (exercise: FillCodeExercise | undefined) => {
    if (!exercise || seenVariants.has(exercise.variant)) return;
    seenVariants.add(exercise.variant);
    candidates.push(exercise);
  };

  if (language === "python") {
    if (parsers.collectionFilter(maskedSource)) {
      pushUnique(buildCollectionFilterFill(item, masked, parsers));
    }
    const observations: TeachingObservation[] = parsers.teachingObservations
      ? parsers.teachingObservations(maskedSource)
      : (() => {
          const single = parsers.teachingObservation(maskedSource);
          return single ? [single] : [];
        })();
    for (const observation of observations) {
      if (observation.kind === "job-202") {
        pushUnique(buildJob202Fill(item, masked));
      } else if (observation.kind === "claim-work") {
        pushUnique(buildClaimWorkFill(item, masked));
      } else if (observation.kind === "number-total") {
        pushUnique(buildNumberTotalFill(item, masked));
      }
    }
    return candidates;
  }

  // JS / TS only
  pushUnique(
    buildSettingsGateFill(item, masked, maskedSource, parsers, language),
  );
  const observations: TeachingObservation[] = parsers.teachingObservations
    ? parsers.teachingObservations(maskedSource)
    : (() => {
        const single = parsers.teachingObservation(maskedSource);
        return single ? [single] : [];
      })();
  for (const observation of observations) {
    if (observation.kind === "string-normalization") {
      pushUnique(buildStringNormFill(item, masked, language));
    } else if (observation.kind === "type-guard-400") {
      pushUnique(buildTypeGuardFill(item, masked, language));
    } else if (observation.kind === "not-found-404") {
      pushUnique(buildNotFoundFill(item, masked, language));
    }
  }
  return candidates;
}

function pickCandidate(
  candidates: FillCodeExercise[],
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  const filtered =
    options?.conceptId === "comprehensions"
      ? candidates.filter((c) => c.variant === "collection-filter")
      : candidates;

  if (filtered.length === 0) return undefined;
  if (filtered.length === 1) return filtered[0];

  const focusLine = options?.focusLine;
  if (focusLine !== undefined) {
    const exact = filtered.filter((c) => c.startLine === focusLine);
    if (exact.length === 1) return exact[0];
    if (exact.length > 1) return undefined;

    const sorted = [...filtered].sort(
      (a, b) =>
        Math.abs(a.startLine - focusLine) - Math.abs(b.startLine - focusLine),
    );
    const bestDist = Math.abs(sorted[0].startLine - focusLine);
    const tied = sorted.filter(
      (c) => Math.abs(c.startLine - focusLine) === bestDist,
    );
    return tied.length === 1 ? tied[0] : undefined;
  }

  // Multiple distinct patterns in the same evidence item with no focusLine: decline conservatively.
  return undefined;
}

export function buildFillCodeExercise(
  item: LessonEvidenceInput,
  parsers: FillCodeParsers,
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  return pickCandidate(collectCandidateExercises(item, parsers), options);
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
  const lineCount = item.content
    ? item.content.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n")
        .length
    : 1;
  const inferredEnd = item.start_line + Math.max(0, lineCount - 1);
  const end = item.end_line ?? inferredEnd;
  return item.start_line <= line && line <= end;
}

export function selectFillCodeExercise(
  evidence: LessonEvidenceInput[],
  parsers: FillCodeParsers,
  focusPath?: string,
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  const focusLine = options?.focusLine;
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
    const exercise = buildFillCodeExercise(item, parsers, options);
    if (exercise) return exercise;
  }

  return undefined;
}
