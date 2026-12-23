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

const JOB_ANY_STATUS_GLOBAL_RE = /\bstatus_code\s*=\s*\d+/g;

const PY_FSTRING_PREFIX_RE =
  /(?:^|[^A-Za-z0-9_])[rR]?[fF]$|(?:^|[^A-Za-z0-9_])[fF][rR]$/;

const JS_REGEX_PREFIX_KEYWORDS = new Set([
  "return",
  "case",
  "throw",
  "typeof",
  "void",
  "delete",
  "in",
  "instanceof",
  "new",
  "of",
  "await",
  "yield",
  "else",
  "do",
]);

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
    let isFString = false;
    let fstringBraceDepth = 0;

    const startsFString = (index: number) =>
      PY_FSTRING_PREFIX_RE.test(
        normalized.slice(Math.max(0, index - 3), index),
      );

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
        if (isFString) {
          if (fstringBraceDepth === 0) {
            if (ch === "{" && normalized[i + 1] === "{") {
              pushChar(" ");
              pushChar(" ");
              i++;
              continue;
            }
            if (ch === "}" && normalized[i + 1] === "}") {
              pushChar(" ");
              pushChar(" ");
              i++;
              continue;
            }
            if (ch === "{") {
              fstringBraceDepth = 1;
              pushChar(" ");
              continue;
            }
            if (ch === "}") {
              ambiguous = true;
              pushChar(" ");
              continue;
            }
          } else {
            if (ch === "'" || ch === '"') {
              // Nested quotes inside f-string expressions (including PEP 701 same-quote nesting) are ambiguous.
              ambiguous = true;
              pushChar(" ");
              continue;
            }
            if (ch === "{") {
              fstringBraceDepth++;
              pushChar(" ");
              continue;
            }
            if (ch === "}") {
              fstringBraceDepth--;
              pushChar(" ");
              continue;
            }
            if (ch === "\n") {
              pushNewline();
            } else {
              pushChar(" ");
            }
            continue;
          }
        }
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          if (isFString && (escaped === "{" || escaped === "}")) {
            // In Python f-strings, `\` does not escape `{` or `}`; do not swallow the brace.
            pushChar(" ");
            continue;
          }
          if (isFString && escaped === "N" && normalized[i + 2] === "{") {
            ambiguous = true;
          }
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
          isFString = false;
          fstringBraceDepth = 0;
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
        if (isFString) {
          if (fstringBraceDepth === 0) {
            if (ch === "{" && normalized[i + 1] === "{") {
              pushChar(ch, " ");
              pushChar(normalized[i + 1], " ");
              i++;
              continue;
            }
            if (ch === "}" && normalized[i + 1] === "}") {
              pushChar(ch, " ");
              pushChar(normalized[i + 1], " ");
              i++;
              continue;
            }
            if (ch === "{") {
              fstringBraceDepth = 1;
              pushChar(ch, " ");
              continue;
            }
            if (ch === "}") {
              ambiguous = true;
              pushChar(ch, " ");
              continue;
            }
          } else {
            if (ch === "\n") {
              ambiguous = true;
              isFString = false;
              fstringBraceDepth = 0;
              state = "code";
              pushNewline();
              continue;
            }
            if (ch === "'" || ch === '"') {
              // Nested quotes inside f-string expressions (including PEP 701 same-quote nesting) are ambiguous.
              ambiguous = true;
              pushChar(ch, " ");
              continue;
            }
            if (ch === "{") {
              fstringBraceDepth++;
              pushChar(ch, " ");
              continue;
            }
            if (ch === "}") {
              fstringBraceDepth--;
              pushChar(ch, " ");
              continue;
            }
            pushChar(ch, " ");
            continue;
          }
        }
        if (ch === "\\" && i + 1 < normalized.length) {
          const escaped = normalized[i + 1];
          if (isFString && (escaped === "{" || escaped === "}")) {
            // In Python f-strings, `\` does not escape `{` or `}`; do not swallow the brace.
            pushChar(ch, " ");
            continue;
          }
          if (isFString && escaped === "N" && normalized[i + 2] === "{") {
            ambiguous = true;
          }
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
          isFString = false;
          fstringBraceDepth = 0;
          pushNewline();
          continue;
        }
        if (ch === quote) {
          pushChar(ch, ch);
          state = "code";
          isFString = false;
          fstringBraceDepth = 0;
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
        isFString = startsFString(i);
        fstringBraceDepth = 0;
        markComment();
        state = "tripleDouble";
        pushChar(" ");
        pushChar(" ");
        pushChar(" ");
        i += 2;
        continue;
      }
      if (next3 === "'''") {
        isFString = startsFString(i);
        fstringBraceDepth = 0;
        markComment();
        state = "tripleSingle";
        pushChar(" ");
        pushChar(" ");
        pushChar(" ");
        i += 2;
        continue;
      }
      if (ch === '"') {
        isFString = startsFString(i);
        fstringBraceDepth = 0;
        state = "doubleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "'") {
        isFString = startsFString(i);
        fstringBraceDepth = 0;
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

    if (
      (state !== "code" && state !== "lineComment") ||
      fstringBraceDepth !== 0
    ) {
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
    let prevSigChar = "";
    let prevWord = "";
    let currentWord = "";
    let lastClosedControlParen = false;
    const parenIsControl: boolean[] = [];
    const CONTROL_PAREN_KEYWORDS = new Set(["if", "while", "for", "with"]);

    const isWordChar = (c: string) => /[A-Za-z0-9_$]/.test(c);
    const flushWord = () => {
      if (currentWord) {
        prevWord = currentWord;
        prevSigChar = currentWord[currentWord.length - 1];
        currentWord = "";
        lastClosedControlParen = false;
      }
    };
    const isRegexStart = () => {
      if (!prevSigChar) return true;
      if (isWordChar(prevSigChar)) {
        return JS_REGEX_PREFIX_KEYWORDS.has(prevWord);
      }
      if (prevSigChar === ")") {
        // After `if (cond)`, `while (cond)`, `for (...)`, `with (...)`, `/` starts a regex.
        return lastClosedControlParen;
      }
      if (
        prevSigChar === "]" ||
        prevSigChar === '"' ||
        prevSigChar === "'" ||
        prevSigChar === "`"
      ) {
        return false;
      }
      return true;
    };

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
          prevSigChar = "`";
          prevWord = "";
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
          prevSigChar = quote;
          prevWord = "";
          pushNewline();
          continue;
        }
        if (ch === quote) {
          pushChar(ch, ch);
          state = "code";
          prevSigChar = quote;
          prevWord = "";
        } else {
          pushChar(ch, " ");
        }
        continue;
      }

      // state === "code"
      if (ch === "/" && next === "/") {
        flushWord();
        markComment();
        state = "lineComment";
        pushChar(" ");
        pushChar(" ");
        i++;
        continue;
      }
      if (ch === "/" && next === "*") {
        flushWord();
        markComment();
        state = "blockComment";
        pushChar(" ");
        pushChar(" ");
        i++;
        continue;
      }
      if (ch === "<" && next === "/") {
        const afterSlash = normalized[i + 2] ?? "";
        if (/[A-Za-z_>]/.test(afterSlash)) {
          // JSX closing tag (e.g. </div> or </>).
          ambiguous = true;
        }
      }
      if (ch === "<") {
        flushWord();
        if (next === ">") {
          // JSX fragment open (<>).
          ambiguous = true;
        } else if (
          /[A-Za-z_]/.test(next ?? "") &&
          isRegexStart() &&
          /^<[A-Za-z_][A-Za-z0-9_.-]*(?:\s|>|\/?>)/.test(
            normalized.slice(i, i + 64),
          )
        ) {
          // JSX opening tag in expression position (including unclosed open tags like `<div>It's don't`).
          ambiguous = true;
        }
        prevSigChar = ch;
        prevWord = "";
        lastClosedControlParen = false;
        pushChar(ch);
        continue;
      }
      if (ch === "/" && next === ">") {
        // JSX self-closing tag (e.g. <Input />).
        ambiguous = true;
      }
      if (ch === "/") {
        flushWord();
        if (isRegexStart()) {
          // Regex literal start is ambiguous without full JS grammar.
          ambiguous = true;
        }
        prevSigChar = "/";
        prevWord = "";
        lastClosedControlParen = false;
        pushChar(ch);
        continue;
      }
      if (ch === "`") {
        flushWord();
        markComment();
        state = "template";
        pushChar(" ");
        continue;
      }
      if (ch === '"') {
        flushWord();
        state = "doubleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "'") {
        flushWord();
        state = "singleQuote";
        pushChar(ch, ch);
        continue;
      }
      if (ch === "\n") {
        flushWord();
        pushNewline();
      } else if (isWordChar(ch)) {
        currentWord += ch;
        pushChar(ch);
      } else {
        if (!/\s/.test(ch)) {
          flushWord();
          if (ch === "(") {
            parenIsControl.push(CONTROL_PAREN_KEYWORDS.has(prevWord));
            lastClosedControlParen = false;
          } else if (ch === ")") {
            lastClosedControlParen = parenIsControl.pop() ?? false;
          } else {
            lastClosedControlParen = false;
          }
          prevSigChar = ch;
          prevWord = "";
        } else {
          flushWord();
        }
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

type CandidateExercise = {
  exercise: FillCodeExercise;
  spanStartLine: number;
  spanEndLine: number;
};

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function rebindsPythonVar(line: string, varName: string): boolean {
  const escaped = escapeRegExp(varName);
  const identRe = new RegExp(`(?<!\\.)\\b${escaped}\\b`);
  const targetIdentRe = new RegExp(`(?<!\\.)\\b${escaped}\\b(?!\\s*[.\\[])`);

  // Walrus operator anywhere in statement/header: (job := ...)
  if (new RegExp(`(?<!\\.)\\b${escaped}\\s*:=`).test(line)) {
    return true;
  }

  // Strip compound-statement headers like `if job: count = 1` or `elif job: ...` or `while job: ...`
  // so the condition variable is not confused with an assignment target or type annotation.
  let stmt = line;
  const headerMatch = /^\s*(?:if|elif|while)\b[^:]*:(.*)$/.exec(stmt);
  if (headerMatch) {
    stmt = headerMatch[1];
    if (!stmt.trim()) return false;
  }

  // del job / del (job, other)
  if (/^\s*del\s+/.test(stmt) && targetIdentRe.test(stmt)) {
    return true;
  }

  // import job / import foo as job / from pkg import job / from pkg import foo as job
  const importMatch = /^\s*(?:from\s+[\w.]+\s+)?import\s+(.+)$/.exec(stmt);
  if (importMatch) {
    for (const part of importMatch[1].split(",")) {
      const cleaned = part.trim();
      if (!cleaned) continue;
      const asParts = cleaned.split(/\s+as\s+/);
      const boundName = (asParts[1] ?? asParts[0]).trim();
      if (
        boundName === varName ||
        (!asParts[1] && boundName.split(".")[0] === varName)
      ) {
        return true;
      }
    }
  }

  // match/case pattern binding: `case job:`, `case [a, job]:`, `case {"k": job}:`, `case Foo(x=job):`, `case _ as job:`
  const caseMatch = /^\s*case\s+(.+?)(?:\s+if\b[^:]*)?:/.exec(stmt);
  if (caseMatch) {
    const pattern = caseMatch[1];
    // Remove class names before `(` and keyword arg names before `=`, then check bound identifiers.
    const stripped = pattern
      .replace(/[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s*(?=\()/g, "")
      .replace(/[A-Za-z_]\w*\s*(?==(?!=))/g, "");
    if (targetIdentRe.test(stripped)) {
      return true;
    }
  }

  // for job in ... / async for a, job in ...
  const forMatch = /^\s*(?:async\s+)?for\s+(.+?)\s+in\b/.exec(stmt);
  if (forMatch && targetIdentRe.test(forMatch[1])) {
    return true;
  }

  // with ... as job: / except ... as job:
  const asRe = /\bas\s+([^:]+?)(?:,|:|$)/g;
  for (const asMatch of stmt.matchAll(asRe)) {
    if (targetIdentRe.test(asMatch[1])) return true;
  }

  // Walrus operator: (job := ...)
  if (new RegExp(`(?<!\\.)\\b${escaped}\\s*:=`).test(stmt)) {
    return true;
  }

  // Top-level assignments (=, +=, etc.), including chained & tuple/list unpacking,
  // while skipping keyword arguments inside (...) and comparisons (==, !=, <=, >=, :=).
  let parenDepth = 0;
  let segmentStart = 0;
  for (let i = 0; i < stmt.length; i++) {
    const ch = stmt[i];
    if (ch === "(") {
      parenDepth++;
      continue;
    }
    if (ch === ")") {
      parenDepth = Math.max(0, parenDepth - 1);
      continue;
    }
    if (ch === ";" && parenDepth === 0) {
      segmentStart = i + 1;
      continue;
    }
    if (ch !== "=" || parenDepth !== 0) continue;

    const prev = stmt[i - 1] ?? "";
    const next = stmt[i + 1] ?? "";
    if (next === "=") {
      i++;
      continue;
    }
    if (prev === "!" || prev === "<" || prev === ">" || prev === ":") {
      continue;
    }

    let lhs = stmt.slice(segmentStart, i).trim();
    // Handle augmented assignment operators (+=, -=, *=, etc.)
    lhs = lhs.replace(/(?:\*\*|\/\/|>>|<<|[+\-*/%&|^])$/, "").trim();
    // Handle type annotation (job: Job = ...)
    const colonIdx = lhs.indexOf(":");
    if (colonIdx !== -1 && identRe.test(lhs.slice(0, colonIdx))) {
      lhs = lhs.slice(0, colonIdx).trim();
    }
    if (targetIdentRe.test(lhs)) {
      return true;
    }
    segmentStart = i + 1;
  }

  return false;
}

function joinPythonLogicalStatements(lines: string[]): string[] {
  const statements: string[] = [];
  let buffer = "";
  let depth = 0;

  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (!trimmed) continue;

    const continues = buffer.length > 0;
    buffer = continues ? `${buffer} ${trimmed}` : trimmed;

    for (const ch of trimmed) {
      if (ch === "(" || ch === "[" || ch === "{") depth++;
      else if (ch === ")" || ch === "]" || ch === "}") {
        depth = Math.max(0, depth - 1);
      }
    }

    const trailingBackslash = /\\$/.test(trimmed);
    if (trailingBackslash) {
      buffer = buffer.slice(0, -1).trimEnd();
      continue;
    }

    if (depth === 0) {
      statements.push(buffer);
      buffer = "";
    }
  }
  if (buffer) statements.push(buffer);
  return statements;
}

function buildSettingsGateFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
  maskedSource: string,
  parsers: FillCodeParsers,
  language: SupportedLanguage,
): CandidateExercise | undefined {
  const settings = parsers.settingsGate(maskedSource);
  if (!settings || settings.length < 2) return undefined;

  const guardRe = new RegExp(
    `^[ \\t]*if\\s*\\((!${settings.join("\\s*\\|\\|\\s*!")})\\)`,
  );
  const matches = findMatchingLines(masked.codeOnlyLines, guardRe);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

  const origLine = masked.lines[hit.index];
  if (!guardRe.test(origLine)) return undefined;

  // Verify `const { ... } = process.env;` precedes the guard in the same scope.
  let hasEnvDestructure = false;
  for (let i = hit.index - 1; i >= 0; i--) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (JS_FUNC_BOUNDARY_RE.test(line)) break;
    if (/^\s*const\s*\{[^}]*\}\s*=\s*process\.env\s*;?\s*$/.test(line)) {
      hasEnvDestructure = true;
      break;
    }
    break;
  }
  if (!hasEnvDestructure) return undefined;

  // Step past the `if (...) { ... }` block and find the following `try { ... }`
  // block in the SAME function scope, verifying `await fetch(` occurs directly
  // inside that `try` block (not in catch/finally, nested functions, or unrelated functions).
  let ifDepth = 0;
  let sawIfOpen = false;
  let afterIfIndex = -1;
  for (let i = hit.index; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (i > hit.index && JS_FUNC_BOUNDARY_RE.test(line)) return undefined;
    const opens = (line.match(/\{/g) ?? []).length;
    const closes = (line.match(/\}/g) ?? []).length;
    if (opens > 0) sawIfOpen = true;
    ifDepth += opens - closes;
    if (sawIfOpen && ifDepth === 0) {
      afterIfIndex = i + 1;
      break;
    }
    if (ifDepth < 0) return undefined;
  }
  if (afterIfIndex === -1) return undefined;

  let tryLineIndex = -1;
  let sawConstBetween = false;
  for (let i = afterIfIndex; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (JS_FUNC_BOUNDARY_RE.test(line)) return undefined;
    if (/^\s*try\s*\{/.test(line)) {
      tryLineIndex = i;
      break;
    }
    if (!sawConstBetween && /^\s*const\s+/.test(line)) {
      sawConstBetween = true;
      continue;
    }
    return undefined;
  }
  if (tryLineIndex === -1) return undefined;

  let tryDepth = 0;
  let nestedFuncDepth: number | undefined;
  let fetchLineIndex = -1;
  let tryEnded = false;
  for (
    let i = tryLineIndex;
    i < masked.codeOnlyLines.length && !tryEnded;
    i++
  ) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;

    // Update depth per brace so `} catch (e) {` and `} finally {` terminate the try block
    // instead of keeping tryDepth at 1 (opens=1, closes=1).
    let enteredNestedOnLine = false;
    if (
      i > tryLineIndex &&
      nestedFuncDepth === undefined &&
      JS_FUNC_BOUNDARY_RE.test(line)
    ) {
      enteredNestedOnLine = true;
    }
    // Multiline implicit arrow (e.g. `const run = async () =>\n  await fetch(API_URL)`):
    // decline conservatively rather than attributing the arrow body's fetch to the try block.
    if (
      i > tryLineIndex &&
      nestedFuncDepth === undefined &&
      /=>\s*$/.test(line)
    ) {
      return undefined;
    }

    const fetchMatch =
      nestedFuncDepth === undefined && !enteredNestedOnLine
        ? /\bawait\s+fetch\s*\(/.exec(line)
        : null;
    if (fetchMatch) {
      const prefixBeforeFetch = line.slice(0, fetchMatch.index);
      const isInlineFunc = /\b(?:async\s+)?function\b|=>/.test(
        prefixBeforeFetch,
      );
      // Verify the try block has not closed before fetchMatch.index on this line.
      let depthAtFetch = tryDepth;
      let closedBeforeFetch = false;
      for (let j = 0; j < fetchMatch.index; j++) {
        if (line[j] === "{") depthAtFetch++;
        else if (line[j] === "}") {
          depthAtFetch--;
          if (depthAtFetch <= 0) {
            closedBeforeFetch = true;
            break;
          }
        }
      }
      if (!isInlineFunc && !closedBeforeFetch && depthAtFetch >= 1) {
        fetchLineIndex = i;
        break;
      }
    }

    if (enteredNestedOnLine) {
      const opens = (line.match(/\{/g) ?? []).length;
      const closes = (line.match(/\}/g) ?? []).length;
      if (opens > closes) {
        nestedFuncDepth = tryDepth;
      }
    }

    let sawOpenOnTryLine = i !== tryLineIndex;
    for (let j = 0; j < line.length; j++) {
      const ch = line[j];
      if (ch === "{") {
        tryDepth++;
        sawOpenOnTryLine = true;
      } else if (ch === "}") {
        tryDepth--;
        if (nestedFuncDepth !== undefined && tryDepth <= nestedFuncDepth) {
          nestedFuncDepth = undefined;
        }
        if (sawOpenOnTryLine && tryDepth <= 0) {
          tryEnded = true;
          break;
        }
      }
    }
  }
  if (fetchLineIndex === -1) return undefined;

  const lineText = origLine.trim();
  const startLine = item.start_line + hit.index;
  const spanEndLine = item.start_line + fetchLineIndex;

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
      exercise: {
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
      },
      spanStartLine: startLine,
      spanEndLine,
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
    exercise: {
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
    },
    spanStartLine: startLine,
    spanEndLine,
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
): CandidateExercise | undefined {
  const matches = findMatchingLines(masked.lines, NOT_FOUND_GUARD_RE);
  if (matches.length !== 1) return undefined;
  const hit = matches[0];
  if (masked.hasComment[hit.index]) return undefined;

  const [, before, guardVar, resVar, statusCode, after] = hit.match;

  // Verify a follow-up `return <resVar>.json(` exists AFTER the guard in the same block scope.
  let braceDepth = 0;
  let followupLineIndex = -1;
  for (let i = hit.index + 1; i < masked.codeOnlyLines.length; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (JS_FUNC_BOUNDARY_RE.test(line)) break;
    const opens = (line.match(/\{/g) ?? []).length;
    const closes = (line.match(/\}/g) ?? []).length;
    if (braceDepth - closes < 0) break;
    const retMatch = NOT_FOUND_RETURN_RE.exec(line);
    if (retMatch && retMatch[1] === resVar && braceDepth === 0) {
      followupLineIndex = i;
      break;
    }
    braceDepth += opens - closes;
  }
  if (followupLineIndex === -1) return undefined;

  const startLine = item.start_line + hit.index;
  const spanEndLine = item.start_line + followupLineIndex;

  return {
    exercise: {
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
    },
    spanStartLine: startLine,
    spanEndLine,
  };
}

function buildJob202Fill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
): CandidateExercise | undefined {
  // Ensure exactly one real `status_code=<digits>` exists across the entire codeOnly source.
  const allCodeStatusMatches = masked.codeOnlyLines
    .join("\n")
    .match(JOB_ANY_STATUS_GLOBAL_RE);
  const decoratorCodeMatches = findMatchingLines(
    masked.codeOnlyLines,
    JOB_202_DECORATOR_RE,
  );
  if (
    decoratorCodeMatches.length !== 1 ||
    !allCodeStatusMatches ||
    allCodeStatusMatches.length !== 1
  ) {
    return undefined;
  }
  const hitIndex = decoratorCodeMatches[0].index;
  if (masked.hasComment[hitIndex]) return undefined;

  // Slice masked.lines using exact offsets from the codeOnlyLines match so a
  // greedy regex can never blank inside a string literal like summary="status_code=202".
  const codeMatch = decoratorCodeMatches[0].match;
  const codeBefore = codeMatch[1];
  const codeStatus = codeMatch[2];
  const origLine = masked.lines[hitIndex];
  if (
    origLine.slice(codeBefore.length, codeBefore.length + codeStatus.length) !==
    codeStatus
  ) {
    return undefined;
  }
  const beforeBlank = origLine.slice(0, codeBefore.length).trimStart();
  const afterBlank = origLine
    .slice(codeBefore.length + codeStatus.length)
    .trimEnd();

  // Decline if any string literal on the same decorator line leaks status_code=... or 202.
  if (
    JOB_ANY_STATUS_RE.test(beforeBlank) ||
    JOB_ANY_STATUS_RE.test(afterBlank) ||
    /202/.test(beforeBlank) ||
    /202/.test(afterBlank)
  ) {
    return undefined;
  }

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

  let returnLineIndex = -1;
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
      returnLineIndex = i;
      break;
    }
  }
  if (returnLineIndex === -1) return undefined;

  const startLine = item.start_line + hitIndex;
  const spanEndLine = item.start_line + returnLineIndex;

  return {
    exercise: {
      variant: "job-202",
      inputMode: "choice",
      title: "Complete the accepted-job status code",
      evidenceId: item.id,
      path: item.path,
      startLine,
      excerptStartLine: item.start_line,
      language: "python",
      beforeBlank,
      afterBlank,
      expectedDisplay: codeStatus,
      expectedValue: codeStatus,
      acceptedAnswers: [codeStatus],
      options: [
        { id: "200", label: "200 (OK — completed)", value: "200" },
        {
          id: "202",
          label: "202 (Accepted for later processing)",
          value: "202",
        },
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
    },
    spanStartLine: startLine,
    spanEndLine,
  };
}

function buildClaimWorkFill(
  item: LessonEvidenceInput,
  masked: MaskedSource,
): CandidateExercise | undefined {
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
  // no intervening def/class or dedent, and no reassignment of lockedVar.
  if (lockedVar !== statusVar || statusHit.index <= lockHit.index) {
    return undefined;
  }
  const lockIndent = lineIndent(lockHit.line);
  const statusIndent = lineIndent(statusHit.line);
  if (statusIndent !== lockIndent) {
    return undefined;
  }
  const interveningLines: string[] = [];
  for (let i = lockHit.index + 1; i < statusHit.index; i++) {
    const line = masked.codeOnlyLines[i];
    if (!line.trim()) continue;
    if (lineIndent(line) < lockIndent) return undefined;
    if (PY_DEF_RE.test(line) || PY_CLASS_RE.test(line)) return undefined;
    if (rebindsPythonVar(line, lockedVar)) return undefined;
    interveningLines.push(line);
  }
  for (const stmt of joinPythonLogicalStatements(interveningLines)) {
    if (rebindsPythonVar(stmt, lockedVar)) return undefined;
  }

  const spanStartLine = item.start_line + lockHit.index;
  const startLine = item.start_line + statusHit.index;
  const display = `${quote}${value}${quote}`;
  const pending = `${quote}pending${quote}`;
  const completed = `${quote}completed${quote}`;

  return {
    exercise: {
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
    },
    spanStartLine,
    spanEndLine: startLine,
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
): CandidateExercise[] {
  const source = item.content ?? "";
  if (!source.trim()) return [];

  const language = inferLanguage(item.path);
  if (!language) return [];

  const masked = maskNonCodeLines(source, language);
  if (masked.ambiguous) return [];

  const maskedSource = masked.lines.join("\n");
  if (!maskedSource.trim()) return [];

  const candidates: CandidateExercise[] = [];
  const seenVariants = new Set<FillCodeVariant>();
  const pushUnique = (candidate: CandidateExercise | undefined) => {
    if (!candidate || seenVariants.has(candidate.exercise.variant)) return;
    seenVariants.add(candidate.exercise.variant);
    candidates.push(candidate);
  };
  const pushSingleLine = (exercise: FillCodeExercise | undefined) => {
    if (!exercise) return;
    pushUnique({
      exercise,
      spanStartLine: exercise.startLine,
      spanEndLine: exercise.startLine,
    });
  };

  if (language === "python") {
    if (parsers.collectionFilter(maskedSource)) {
      pushSingleLine(buildCollectionFilterFill(item, masked, parsers));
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
        pushSingleLine(buildNumberTotalFill(item, masked));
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
      pushSingleLine(buildStringNormFill(item, masked, language));
    } else if (observation.kind === "type-guard-400") {
      pushSingleLine(buildTypeGuardFill(item, masked, language));
    } else if (observation.kind === "not-found-404") {
      pushUnique(buildNotFoundFill(item, masked, language));
    }
  }
  return candidates;
}

function contentLineCount(item: LessonEvidenceInput): number {
  if (!item.content) return 0;
  return item.content.replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n")
    .length;
}

function pickCandidate(
  item: LessonEvidenceInput,
  candidates: CandidateExercise[],
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  const filtered =
    options?.conceptId === "comprehensions"
      ? candidates.filter((c) => c.exercise.variant === "collection-filter")
      : candidates;

  if (filtered.length === 0) return undefined;

  const focusLine = options?.focusLine;
  if (focusLine !== undefined) {
    if (!containsLine(item, focusLine)) return undefined;

    const exact = filtered.filter((c) => c.exercise.startLine === focusLine);
    if (exact.length === 1) return exact[0].exercise;
    if (exact.length > 1) return undefined;

    const containing = filtered.filter(
      (c) => c.spanStartLine <= focusLine && focusLine <= c.spanEndLine,
    );
    if (containing.length === 1) return containing[0].exercise;
    if (containing.length > 1) return undefined;

    // If focusLine points at an actual line inside content that does not belong
    // to any exercise span, decline rather than returning a different statement.
    const actualCount = contentLineCount(item);
    if (
      actualCount > 0 &&
      item.start_line <= focusLine &&
      focusLine < item.start_line + actualCount
    ) {
      return undefined;
    }

    // Metadata-only range (focusLine within [start_line, end_line] past content lines).
    if (filtered.length === 1) return filtered[0].exercise;
    const sorted = [...filtered].sort(
      (a, b) =>
        Math.abs(a.exercise.startLine - focusLine) -
        Math.abs(b.exercise.startLine - focusLine),
    );
    const bestDist = Math.abs(sorted[0].exercise.startLine - focusLine);
    const tied = sorted.filter(
      (c) => Math.abs(c.exercise.startLine - focusLine) === bestDist,
    );
    return tied.length === 1 ? tied[0].exercise : undefined;
  }

  if (filtered.length === 1) return filtered[0].exercise;

  // Multiple distinct patterns in the same evidence item with no focusLine: decline conservatively.
  return undefined;
}

export function buildFillCodeExercise(
  item: LessonEvidenceInput,
  parsers: FillCodeParsers,
  options?: SelectFillCodeOptions,
): FillCodeExercise | undefined {
  if (
    options?.focusLine !== undefined &&
    !containsLine(item, options.focusLine)
  ) {
    return undefined;
  }
  return pickCandidate(item, collectCandidateExercises(item, parsers), options);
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
  const pathFiltered = focusPath
    ? evidence.filter((item) => item.path === focusPath)
    : evidence;
  const ordered =
    focusLine !== undefined
      ? pathFiltered
          .filter((item) => containsLine(item, focusLine))
          .sort(
            (a, b) =>
              Math.abs(a.start_line - focusLine) -
              Math.abs(b.start_line - focusLine),
          )
      : pathFiltered;

  for (const item of ordered) {
    const exercise = buildFillCodeExercise(item, parsers, options);
    if (exercise) return exercise;
  }

  return undefined;
}
