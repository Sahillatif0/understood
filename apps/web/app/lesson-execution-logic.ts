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
  const variant = exercise.kind === "choice-scenario" ? exercise.variant : "";
  return JSON.stringify([
    exercise.evidenceId,
    exercise.path,
    exercise.startLine,
    exercise.kind,
    variant,
    exercise.expression,
  ]);
}

export type LessonEvidenceInput = {
  id: string;
  path: string;
  start_line: number;
  end_line?: number;
  content?: string;
  partial?: boolean;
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

type SourceLang = "js" | "py";

function detectLanguage(path: string): SourceLang | undefined {
  if (/\.py$/i.test(path)) return "py";
  if (/\.(?:[cm]?[jt]sx?)$/i.test(path)) return "js";
  return undefined;
}

function blankSpan(chars: string[], start: number, end: number): void {
  for (let i = start; i < end; i++) {
    if (chars[i] !== "\n" && chars[i] !== "\r") {
      chars[i] = " ";
    }
  }
}

/**
 * Produces a same-length, newline-preserving view where comments, Python
 * triple-quoted strings/docstrings, JS/TS template literals, and single-line
 * string contents are replaced with spaces. Returns undefined on unclosed
 * delimiters so truncated/ambiguous snippets fail closed.
 */
function maskNonCode(source: string, lang: SourceLang): string | undefined {
  const normalized = source;
  const out = normalized.split("");
  const len = normalized.length;
  let i = 0;

  if (lang === "py") {
    while (i < len) {
      const ch = normalized[i];
      if (ch === "#") {
        const start = i;
        while (i < len && normalized[i] !== "\n" && normalized[i] !== "\r") i++;
        blankSpan(out, start, i);
        continue;
      }
      if (
        (ch === '"' || ch === "'") &&
        normalized[i + 1] === ch &&
        normalized[i + 2] === ch
      ) {
        const quote = ch.repeat(3);
        const start = i;
        i += 3;
        let closed = false;
        while (i < len) {
          if (normalized[i] === "\\") {
            i += 2;
            continue;
          }
          if (normalized.startsWith(quote, i)) {
            i += 3;
            closed = true;
            break;
          }
          i++;
        }
        if (!closed) return undefined;
        blankSpan(out, start, i);
        continue;
      }
      if (ch === '"' || ch === "'") {
        const quote = ch;
        const innerStart = i + 1;
        i++;
        let closed = false;
        while (i < len) {
          if (normalized[i] === "\\") {
            i += 2;
            continue;
          }
          if (normalized[i] === "\n" || normalized[i] === "\r") {
            return undefined;
          }
          if (normalized[i] === quote) {
            blankSpan(out, innerStart, i);
            i++;
            closed = true;
            break;
          }
          i++;
        }
        if (!closed) return undefined;
        continue;
      }
      i++;
    }
    return out.join("");
  }

  // JS / TS / JSX / TSX
  while (i < len) {
    const ch = normalized[i];
    const next = normalized[i + 1];
    if (ch === "/" && next === "/") {
      const start = i;
      i += 2;
      while (i < len && normalized[i] !== "\n" && normalized[i] !== "\r") i++;
      blankSpan(out, start, i);
      continue;
    }
    if (ch === "/" && next === "*") {
      const start = i;
      i += 2;
      let closed = false;
      while (i < len) {
        if (normalized[i] === "*" && normalized[i + 1] === "/") {
          i += 2;
          closed = true;
          break;
        }
        i++;
      }
      if (!closed) return undefined;
      blankSpan(out, start, i);
      continue;
    }
    if (ch === "`") {
      const start = i;
      i++;
      let closed = false;
      while (i < len) {
        if (normalized[i] === "\\") {
          i += 2;
          continue;
        }
        if (normalized[i] === "`") {
          i++;
          closed = true;
          break;
        }
        i++;
      }
      if (!closed) return undefined;
      blankSpan(out, start, i);
      continue;
    }
    if (ch === '"' || ch === "'") {
      const quote = ch;
      const innerStart = i + 1;
      i++;
      let closed = false;
      while (i < len) {
        if (normalized[i] === "\\") {
          i += 2;
          continue;
        }
        if (normalized[i] === "\n" || normalized[i] === "\r") {
          return undefined;
        }
        if (normalized[i] === quote) {
          blankSpan(out, innerStart, i);
          i++;
          closed = true;
          break;
        }
        i++;
      }
      if (!closed) return undefined;
      continue;
    }
    i++;
  }
  return out.join("");
}

function lineIndexFromOffset(text: string, offset: number): number {
  let line = 0;
  for (let i = 0; i < offset; i++) {
    if (text[i] === "\n") line++;
  }
  return line;
}

function firstVerifiedLineIndex(
  lines: string[],
  pattern: RegExp,
): number | undefined {
  for (let i = 0; i < lines.length; i++) {
    if (pattern.test(lines[i])) return i;
  }
  return undefined;
}

function findMatchingBrace(masked: string, openBraceIndex: number): number {
  let depth = 0;
  for (let i = openBraceIndex; i < masked.length; i++) {
    if (masked[i] === "{") depth++;
    else if (masked[i] === "}") {
      depth--;
      if (depth === 0) return i;
    }
  }
  return -1;
}

function verifiedSettingsGate(
  source: string,
  masked: string,
): { settings: string[]; expression: string; lineIndex: number } | undefined {
  const headerRe =
    /^[ \t]*const\s*\{\s*(\w+(?:\s*,\s*\w+){1,4})\s*\}\s*=\s*process\.env\s*;\s*(if\s*\((!\w+(?:\s*\|\|\s*!\w+)+)\)\s*\{\s*return\s*\{\s*status:\s*(?:" *"|' *')[^}]*\}\s*;\s*\})\s*(?:const [^\n]+\n\s*)?try\s*\{/m;
  const match = headerRe.exec(masked);
  if (!match) return undefined;

  const configured = match[1].split(/\s*,\s*/);
  const checked = match[3].split(/\s*\|\|\s*/).map((key) => key.slice(1));
  if (
    checked.length < 2 ||
    checked.length !== new Set(checked).size ||
    !checked.every((key) => configured.includes(key))
  ) {
    return undefined;
  }

  const guardStart = match.index + match[0].indexOf(match[2]);
  const guardEnd = guardStart + match[2].length;
  const originalGuard = source.slice(guardStart, guardEnd);
  if (!/status:\s*["']error["']/.test(originalGuard)) {
    return undefined;
  }

  const openBraceIndex = match.index + match[0].lastIndexOf("{");
  const closeBraceIndex = findMatchingBrace(masked, openBraceIndex);
  if (closeBraceIndex === -1) return undefined;

  const tryBodyMasked = masked.slice(openBraceIndex + 1, closeBraceIndex);
  if (!/\bawait\s+fetch\(/.test(tryBodyMasked)) {
    return undefined;
  }

  return {
    settings: checked,
    expression: originalGuard.replace(/\s+/g, " ").trim(),
    lineIndex: lineIndexFromOffset(masked, guardStart),
  };
}

function verifiedPythonJob202(
  originalLines: string[],
  maskedLines: string[],
): { expression: string; lineIndex: number } | undefined {
  const defRe = /^([ \t]*)(?:async\s+)?def\s+\w+\s*\(/;
  const route202Re = /\bstatus_code\s*=\s*202\b/;
  const returnJobRe = /\breturn\s+\w+\([^\n]*\bjob_id\s*=/;

  for (let i = 0; i < maskedLines.length; i++) {
    const defMatch = defRe.exec(maskedLines[i]);
    if (!defMatch) continue;
    const defIndent = defMatch[1].length;

    // Look directly upward for decorators attached to this def (skip blank lines only).
    let decoratorLine: number | undefined;
    for (let d = i - 1; d >= 0; d--) {
      const trimmed = maskedLines[d].trim();
      if (!trimmed) continue;
      if (!trimmed.startsWith("@")) break;
      if (route202Re.test(maskedLines[d])) {
        decoratorLine = d;
        break;
      }
    }
    if (decoratorLine === undefined) continue;

    // Scan only this def's indented body.
    for (let b = i + 1; b < maskedLines.length; b++) {
      const line = maskedLines[b];
      if (line.trim() && line.search(/\S/) <= defIndent) break;
      if (returnJobRe.test(line)) {
        return {
          expression: [
            originalLines[decoratorLine].trim(),
            originalLines[b].trim(),
          ].join("\n"),
          lineIndex: decoratorLine,
        };
      }
    }
  }
  return undefined;
}

function verifiedPythonClaimWork(
  originalLines: string[],
  maskedLines: string[],
): { expression: string; lineIndex: number } | undefined {
  const defRe = /^([ \t]*)(?:async\s+)?def\s+\w+\s*\(/;
  const lockRe = /\.with_for_update\(/;
  const statusRe = /\.status\s*=\s*(?:" *"|' *')/;
  const runningOriginalRe = /\.status\s*=\s*["']running["']/;

  const findPairInRange = (
    start: number,
    end: number,
  ): { expression: string; lineIndex: number } | undefined => {
    let lockLine: number | undefined;
    for (let i = start; i < end; i++) {
      if (lockLine === undefined && lockRe.test(maskedLines[i])) {
        lockLine = i;
        continue;
      }
      if (
        lockLine !== undefined &&
        statusRe.test(maskedLines[i]) &&
        runningOriginalRe.test(originalLines[i])
      ) {
        return {
          expression: [
            originalLines[lockLine].trim(),
            originalLines[i].trim(),
          ].join("\n"),
          lineIndex: lockLine,
        };
      }
    }
    return undefined;
  };

  let sawDef = false;
  for (let i = 0; i < maskedLines.length; i++) {
    const defMatch = defRe.exec(maskedLines[i]);
    if (!defMatch) continue;
    sawDef = true;
    const defIndent = defMatch[1].length;
    let end = i + 1;
    while (end < maskedLines.length) {
      const line = maskedLines[end];
      if (line.trim() && line.search(/\S/) <= defIndent) break;
      end++;
    }
    const pair = findPairInRange(i + 1, end);
    if (pair) return pair;
    i = end - 1;
  }

  // Only allow un-headed snippets when no def header appears anywhere in the snippet.
  if (!sawDef) {
    return findPairInRange(0, maskedLines.length);
  }
  return undefined;
}

function verifiedJsNotFound404(
  masked: string,
  originalLines: string[],
): { expression: string; guardVar: string; lineIndex: number } | undefined {
  const guardRe = /if\s*\(!(\w+)\)\s*return\s+\w+\.status\(404\)\.json\(/;
  const match = guardRe.exec(masked);
  if (!match) return undefined;

  const afterGuard = masked.slice(match.index + match[0].length);
  // Stop at the end of the enclosing block/function (brace depth < 0).
  let depth = 0;
  let scopeEnd = afterGuard.length;
  for (let i = 0; i < afterGuard.length; i++) {
    if (afterGuard[i] === "{") depth++;
    else if (afterGuard[i] === "}") {
      depth--;
      if (depth < 0) {
        scopeEnd = i;
        break;
      }
    }
  }
  const restOfScope = afterGuard.slice(0, scopeEnd);
  if (!/\breturn\s+\w+\.json\(/.test(restOfScope)) {
    return undefined;
  }

  const lineIdx = lineIndexFromOffset(masked, match.index);
  return {
    expression: originalLines[lineIdx]?.trim() ?? match[0].trim(),
    guardVar: match[1],
    lineIndex: lineIdx,
  };
}

export function buildExecutionExercise(
  item: LessonEvidenceInput,
  parsers: SourceBehaviorParsers,
): ExecutionExercise | undefined {
  if (item.partial) return undefined;
  const source = item.content ?? "";
  if (!source.trim()) return undefined;

  const lang = detectLanguage(item.path);
  if (!lang) return undefined;

  const masked = maskNonCode(source, lang);
  if (masked === undefined) return undefined;

  const originalLines = normalizeLines(source);
  const maskedLines = normalizeLines(masked);

  if (lang === "py") {
    const filterRe =
      /^\s*return \[([A-Za-z_]\w*) for \1 in ([A-Za-z_]\w*) if (not )?\1\[(?:" *"|' *')\]\]\s*$/;
    const filterLineIdx = firstVerifiedLineIndex(maskedLines, filterRe);
    if (filterLineIdx !== undefined) {
      const originalLine = originalLines[filterLineIdx];
      const predicate = parsers.collectionFilter(originalLine);
      if (predicate) {
        return {
          kind: "collection-filter",
          title: "Predict the filter result",
          evidenceId: item.id,
          path: item.path,
          startLine: item.start_line + filterLineIdx,
          expression: originalLine.trim(),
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
    }
  }

  if (lang === "js") {
    const verifiedGate = verifiedSettingsGate(source, masked);
    if (verifiedGate) {
      const defaultPresent: Record<string, boolean> = {};
      verifiedGate.settings.forEach((key, index) => {
        defaultPresent[key] = index !== 0;
      });
      return {
        kind: "settings-gate",
        title: "Trace the settings guard",
        evidenceId: item.id,
        path: item.path,
        startLine: item.start_line + verifiedGate.lineIndex,
        expression: verifiedGate.expression,
        prompt:
          "With the settings toggled above, what does this guard do next?",
        hint: "The || (OR) condition stops execution as soon as any single required setting is missing.",
        note: `${BASE_NOTE} An attempted fetch does not confirm external delivery.`,
        settings: verifiedGate.settings,
        defaultPresent,
      };
    }
  }

  const observations: TeachingObservation[] = parsers.teachingObservations
    ? parsers.teachingObservations(masked)
    : (() => {
        const single = parsers.teachingObservation(masked);
        return single ? [single] : [];
      })();

  for (const observation of observations) {
    const exercise = buildObservationExercise(
      item,
      lang,
      masked,
      originalLines,
      maskedLines,
      observation,
    );
    if (exercise) return exercise;
  }

  // Fallback checks for patterns whose quoted literals were blanked in `masked`.
  if (lang === "js") {
    const typeGuardIdx = firstVerifiedLineIndex(
      maskedLines,
      /^[ \t]*if \(typeof [\w$]+ !== (?:" *"|' *')\) return \w+\.sendStatus\(400\)/,
    );
    if (
      typeGuardIdx !== undefined &&
      /!==\s*['"]string['"]/.test(originalLines[typeGuardIdx])
    ) {
      return buildTypeGuardExercise(
        item,
        originalLines[typeGuardIdx].trim(),
        typeGuardIdx,
      );
    }
  }
  if (lang === "py") {
    const claimExpr = verifiedPythonClaimWork(originalLines, maskedLines);
    if (claimExpr) {
      return buildClaimWorkExercise(
        item,
        claimExpr.expression,
        claimExpr.lineIndex,
      );
    }
  }
  return undefined;
}

function buildTypeGuardExercise(
  item: LessonEvidenceInput,
  expr: string,
  lineIndex: number,
): ExecutionExercise {
  const checkedVariable = /\btypeof\s+([\w$]+)\s*!==/.exec(expr)?.[1];
  return {
    kind: "choice-scenario",
    variant: "type-guard-400",
    title: "Trace the type check",
    evidenceId: item.id,
    path: item.path,
    startLine: item.start_line + lineIndex,
    expression: expr,
    prompt: `If execution reaches this guard with ${checkedVariable} set to the selected value, which branch runs?`,
    hint: 'Check whether typeof matches "string". Only non-string values trigger the early HTTP 400 return.',
    note: `${BASE_NOTE} Assumes sendStatus behaves as an HTTP response method.`,
    sampleLabel: `Value of ${checkedVariable}`,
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
            'typeof 42 is "number", which is not "string", so this line calls sendStatus(400) and returns its result.',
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

function buildClaimWorkExercise(
  item: LessonEvidenceInput,
  expr: string,
  lineIndex: number,
): ExecutionExercise {
  return {
    kind: "choice-scenario",
    variant: "claim-work",
    title: "Trace the job claim",
    evidenceId: item.id,
    path: item.path,
    startLine: item.start_line + lineIndex,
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

function buildObservationExercise(
  item: LessonEvidenceInput,
  lang: SourceLang,
  masked: string,
  originalLines: string[],
  maskedLines: string[],
  observation: TeachingObservation,
): ExecutionExercise | undefined {
  if (observation.kind === "string-normalization" && lang === "js") {
    const idx = firstVerifiedLineIndex(
      maskedLines,
      /^[ \t]*return [\w$]+\.trim\(\)\.toLowerCase\(\)[ \t]*;?[ \t]*$/,
    );
    if (idx === undefined) return undefined;
    const expr = originalLines[idx].trim();
    return {
      kind: "choice-scenario",
      variant: "string-normalization",
      title: "Predict the cleaned label",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line + idx,
      expression: expr,
      prompt:
        "If execution reaches this return with the variable set to the selected string, what string results?",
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

  if (observation.kind === "number-total" && lang === "py") {
    const idx = firstVerifiedLineIndex(
      maskedLines,
      /^[ \t]*return sum\([\w]+\)\s*$/,
    );
    if (idx === undefined) return undefined;
    const expr = originalLines[idx].trim();
    return {
      kind: "choice-scenario",
      variant: "number-total",
      title: "Predict the total",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line + idx,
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

  if (observation.kind === "type-guard-400" && lang === "js") {
    const idx = firstVerifiedLineIndex(
      maskedLines,
      /^[ \t]*if \(typeof [\w$]+ !== (?:" *"|' *')\) return \w+\.sendStatus\(400\)/,
    );
    if (idx === undefined || !/!==\s*['"]string['"]/.test(originalLines[idx])) {
      return undefined;
    }
    return buildTypeGuardExercise(item, originalLines[idx].trim(), idx);
  }

  if (observation.kind === "not-found-404" && lang === "js") {
    const verified = verifiedJsNotFound404(masked, originalLines);
    if (!verified) return undefined;
    const { expression: expr, guardVar } = verified;
    return {
      kind: "choice-scenario",
      variant: "not-found-404",
      title: "Trace the lookup response",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line + verified.lineIndex,
      expression: expr,
      prompt: "What does this guard do for the selected lookup result?",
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
              { id: "continue", label: "Skips this 404 return" },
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
              { id: "continue", label: "Skips this 404 return" },
            ],
            correctId: "continue",
            explanation: `When ${guardVar} is truthy, this 404 guard is skipped. Later branches or errors can still determine a different response.`,
            trace: [
              { label: "Lookup result", value: "{ id: 1 } (truthy)" },
              { label: `Guard check (!${guardVar})`, value: "false" },
              { label: "Guard outcome", value: "Continues past this guard" },
            ],
          },
        },
      ],
    };
  }

  if (observation.kind === "job-202" && lang === "py") {
    const expr = verifiedPythonJob202(originalLines, maskedLines);
    if (!expr) return undefined;
    return {
      kind: "choice-scenario",
      variant: "job-202",
      title: "Interpret the HTTP 202 response",
      evidenceId: item.id,
      path: item.path,
      startLine: item.start_line + expr.lineIndex,
      expression: expr.expression,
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
  if (focusLine !== undefined && !focusPath) return undefined;
  const candidates = evidence.filter(
    (item) =>
      (!focusPath || item.path === focusPath) &&
      (focusLine === undefined || containsLine(item, focusLine)),
  );
  for (const item of candidates) {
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
