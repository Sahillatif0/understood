export type ExecutionFactKind =
  | "comprehension_filter"
  | "sum_return"
  | "membership_return"
  | "ternary_return"
  | "len_return";

export type MembershipContainerKind = "tuple" | "list" | "set";

export type MembershipOperator = "in" | "not in";

export type ComparisonOperator = "==" | "!=" | "<" | "<=" | ">" | ">=";

export type TargetAccess =
  | { kind: "name" }
  | { kind: "attribute"; field: string }
  | { kind: "subscript"; key: string };

export type ExecutionFactAssumption = {
  id: string;
  description: string;
};

export type ComprehensionFilterData = {
  collection: string;
  target: string;
  output_expression: string;
  output_access: TargetAccess;
  predicate_expression: string;
  predicate_kind: "attribute" | "subscript" | "comparison";
  access: TargetAccess;
  negated: boolean;
  operator: ComparisonOperator | null;
  literal_value: boolean | number | string | null;
};

export type SumReturnData = {
  function_name: string;
  parameters: string[];
  argument_expression: string;
  start_value: number;
  iterable: string;
  target: string | null;
  value_expression: string;
  predicate_expression: null;
  access: TargetAccess;
};

export type MembershipLiteral = boolean | number | string | null;

export type MembershipReturnData = {
  function_name: string;
  parameters: string[];
  target: string;
  operator: MembershipOperator;
  negated: boolean;
  container_kind: MembershipContainerKind;
  values: MembershipLiteral[];
};

export type TernaryReturnData = {
  function_name: string;
  parameters: string[];
  condition: string;
  negated: boolean;
  true_value: MembershipLiteral;
  false_value: MembershipLiteral;
};

export type LenReturnData = {
  function_name: string;
  parameters: string[];
  target: string;
};

type ExecutionFactBase = {
  language: "python";
  path: string;
  start_line: number;
  end_line: number;
  expression: string;
  enclosing_scope: string | null;
  assumptions: ExecutionFactAssumption[];
  evidence_id?: string;
};

export type ComprehensionFilterFact = ExecutionFactBase & {
  kind: "comprehension_filter";
  concept_id: "comprehensions";
  data: ComprehensionFilterData;
};

export type SumReturnFact = ExecutionFactBase & {
  kind: "sum_return";
  concept_id: "functions";
  enclosing_scope: string;
  data: SumReturnData;
};

export type MembershipReturnFact = ExecutionFactBase & {
  kind: "membership_return";
  concept_id: "functions";
  enclosing_scope: string;
  data: MembershipReturnData;
};

export type TernaryReturnFact = ExecutionFactBase & {
  kind: "ternary_return";
  concept_id: "functions";
  enclosing_scope: string;
  data: TernaryReturnData;
};

export type LenReturnFact = ExecutionFactBase & {
  kind: "len_return";
  concept_id: "functions";
  enclosing_scope: string;
  data: LenReturnData;
};

export type ExecutionFact =
  | ComprehensionFilterFact
  | SumReturnFact
  | MembershipReturnFact
  | TernaryReturnFact
  | LenReturnFact;

export type LessonExecutionFactContext = {
  conceptId: string;
  focusPath?: string;
  focusLine?: number;
  evidenceIds?: string[];
};

export type PracticeOption = {
  id: string;
  label: string;
};

export type PracticeTraceStep = {
  label: string;
  value: string;
};

export type ComprehensionSampleItem = {
  id: string;
  label: string;
  value: unknown;
  outputValue: unknown;
  outputLabel: string;
  predicateValue: unknown;
  passes: boolean;
  reason: string;
};

export type ComprehensionPracticeScenario = {
  id: string;
  label: string;
  prompt: string;
  options: PracticeOption[];
  correctId: string;
  explanation: string;
  trace: PracticeTraceStep[];
};

export type SumPracticeScenario = {
  id: string;
  label: string;
  itemsLabel: string;
  prompt: string;
  options: PracticeOption[];
  correctId: string;
  explanation: string;
  trace: PracticeTraceStep[];
  result: number;
};

export type MembershipPracticeScenario = {
  id: string;
  label: string;
  candidateLabel: string;
  prompt: string;
  options: PracticeOption[];
  correctId: string;
  explanation: string;
  trace: PracticeTraceStep[];
  result: boolean;
};

export type TernaryPracticeScenario = {
  id: string;
  label: string;
  inputLabel: string;
  prompt: string;
  options: PracticeOption[];
  correctId: string;
  explanation: string;
  trace: PracticeTraceStep[];
  result: MembershipLiteral;
};

export type LenPracticeScenario = {
  id: string;
  label: string;
  itemsLabel: string;
  prompt: string;
  options: PracticeOption[];
  correctId: string;
  explanation: string;
  trace: PracticeTraceStep[];
  result: number;
};

export type ExecutionFactPracticeModel =
  | {
      kind: "comprehension_filter";
      fact: ComprehensionFilterFact;
      title: string;
      citationLabel: string;
      hint: string;
      samples: ComprehensionSampleItem[];
      scenarios: ComprehensionPracticeScenario[];
      boundaryNote: string;
    }
  | {
      kind: "sum_return";
      fact: SumReturnFact;
      title: string;
      citationLabel: string;
      hint: string;
      scenarios: SumPracticeScenario[];
      boundaryNote: string;
    }
  | {
      kind: "membership_return";
      fact: MembershipReturnFact;
      title: string;
      citationLabel: string;
      hint: string;
      scenarios: MembershipPracticeScenario[];
      boundaryNote: string;
    }
  | {
      kind: "ternary_return";
      fact: TernaryReturnFact;
      title: string;
      citationLabel: string;
      hint: string;
      scenarios: TernaryPracticeScenario[];
      boundaryNote: string;
    }
  | {
      kind: "len_return";
      fact: LenReturnFact;
      title: string;
      citationLabel: string;
      hint: string;
      scenarios: LenPracticeScenario[];
      boundaryNote: string;
    };

const COMPARISON_OPERATORS = new Set<ComparisonOperator>([
  "==",
  "!=",
  "<",
  "<=",
  ">",
  ">=",
]);

const ORDERING_OPERATORS = new Set<ComparisonOperator>(["<", "<=", ">", ">="]);

const STATIC_BOUNDARY_NOTE =
  "Derived strictly from the indexed Python AST. Sample inputs are illustrative only — this practice never executes repository code or verifies runtime types or exceptions.";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

function isPositiveInt(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    Number.isFinite(value) &&
    value >= 1
  );
}

function isFiniteNumber(value: unknown): value is number {
  return (
    typeof value === "number" &&
    Number.isFinite(value) &&
    (!Number.isInteger(value) || Number.isSafeInteger(value))
  );
}

function isPythonPath(value: unknown): value is string {
  return isNonEmptyString(value) && value.toLowerCase().endsWith(".py");
}

function isAsciiString(value: string): boolean {
  for (let i = 0; i < value.length; i++) {
    if (value.charCodeAt(i) > 0x7f) return false;
  }
  return true;
}

function parseTargetAccess(value: unknown): TargetAccess | undefined {
  if (!isRecord(value)) return undefined;
  if (value.kind === "name") {
    return { kind: "name" };
  }
  if (value.kind === "attribute" && isNonEmptyString(value.field)) {
    return { kind: "attribute", field: value.field };
  }
  if (value.kind === "subscript" && isNonEmptyString(value.key)) {
    return { kind: "subscript", key: value.key };
  }
  return undefined;
}

function parseAssumptions(
  value: unknown,
): ExecutionFactAssumption[] | undefined {
  if (!Array.isArray(value) || value.length === 0) return undefined;
  const parsed: ExecutionFactAssumption[] = [];
  for (const item of value) {
    if (
      !isRecord(item) ||
      !isNonEmptyString(item.id) ||
      !isNonEmptyString(item.description)
    ) {
      return undefined;
    }
    parsed.push({ id: item.id, description: item.description });
  }
  return parsed;
}

function isSafeLiteral(
  value: unknown,
): value is boolean | number | string | null {
  if (
    value === null ||
    typeof value === "boolean" ||
    typeof value === "string"
  ) {
    return true;
  }
  return isFiniteNumber(value);
}

const MEMBERSHIP_CONTAINER_KINDS = new Set<MembershipContainerKind>([
  "tuple",
  "list",
  "set",
]);

function parseMembershipValues(
  value: unknown,
): MembershipLiteral[] | undefined {
  if (!Array.isArray(value) || value.length < 1 || value.length > 12) {
    return undefined;
  }
  const parsed: MembershipLiteral[] = [];
  for (const item of value) {
    if (!isSafeLiteral(item)) return undefined;
    parsed.push(item);
  }
  return parsed;
}

function pythonEqual(a: MembershipLiteral, b: MembershipLiteral): boolean {
  if (a === b) return true;
  if (
    (typeof a === "boolean" || typeof a === "number") &&
    (typeof b === "boolean" || typeof b === "number")
  ) {
    return Number(a) === Number(b);
  }
  return false;
}

function formatMembershipContainer(
  kind: MembershipContainerKind,
  values: MembershipLiteral[],
): string {
  const formatted = values.map(formatPythonLiteral).join(", ");
  if (kind === "tuple") {
    return values.length === 1 ? `(${formatted},)` : `(${formatted})`;
  }
  if (kind === "set") {
    return `{${formatted}}`;
  }
  return `[${formatted}]`;
}

function pickMissingMembershipCandidate(
  values: MembershipLiteral[],
): MembershipLiteral {
  const pool: MembershipLiteral[] = [
    "other",
    "missing",
    "unknown",
    99,
    -1,
    42,
    null,
  ];
  for (const candidate of pool) {
    if (!values.some((item) => pythonEqual(item, candidate))) {
      return candidate;
    }
  }
  let suffix = 1;
  while (values.some((item) => item === `other_${suffix}`)) {
    suffix += 1;
  }
  return `other_${suffix}`;
}

export function parseExecutionFact(raw: unknown): ExecutionFact | undefined {
  if (!isRecord(raw)) return undefined;
  if (raw.language !== "python") return undefined;
  if (!isPythonPath(raw.path)) return undefined;
  if (!isPositiveInt(raw.start_line) || !isPositiveInt(raw.end_line)) {
    return undefined;
  }
  if (raw.start_line > raw.end_line) return undefined;
  if (!isNonEmptyString(raw.expression)) return undefined;
  if (raw.enclosing_scope !== null && !isNonEmptyString(raw.enclosing_scope)) {
    return undefined;
  }
  if (raw.evidence_id !== undefined && !isNonEmptyString(raw.evidence_id)) {
    return undefined;
  }
  const assumptions = parseAssumptions(raw.assumptions);
  if (!assumptions) return undefined;
  if (!isRecord(raw.data)) return undefined;

  const base: ExecutionFactBase = {
    language: "python",
    path: raw.path,
    start_line: raw.start_line,
    end_line: raw.end_line,
    expression: raw.expression,
    enclosing_scope: raw.enclosing_scope,
    assumptions,
    ...(raw.evidence_id !== undefined ? { evidence_id: raw.evidence_id } : {}),
  };

  if (raw.kind === "comprehension_filter") {
    if (raw.concept_id !== "comprehensions") return undefined;
    const data = raw.data;
    if (
      !isNonEmptyString(data.collection) ||
      !isNonEmptyString(data.target) ||
      data.collection === data.target ||
      !isNonEmptyString(data.output_expression) ||
      !isNonEmptyString(data.predicate_expression) ||
      typeof data.negated !== "boolean"
    ) {
      return undefined;
    }
    const outputAccess = parseTargetAccess(data.output_access);
    const access = parseTargetAccess(data.access);
    if (!outputAccess || !access) return undefined;

    if (
      data.predicate_kind === "attribute" ||
      data.predicate_kind === "subscript"
    ) {
      if (access.kind !== data.predicate_kind) return undefined;
      if (data.operator !== null || data.literal_value !== null) {
        return undefined;
      }
      return {
        ...base,
        kind: "comprehension_filter",
        concept_id: "comprehensions",
        data: {
          collection: data.collection,
          target: data.target,
          output_expression: data.output_expression,
          output_access: outputAccess,
          predicate_expression: data.predicate_expression,
          predicate_kind: data.predicate_kind,
          access,
          negated: data.negated,
          operator: null,
          literal_value: null,
        },
      };
    }

    if (data.predicate_kind === "comparison") {
      if (data.negated !== false) return undefined;
      if (
        typeof data.operator !== "string" ||
        !COMPARISON_OPERATORS.has(data.operator as ComparisonOperator)
      ) {
        return undefined;
      }
      const operator = data.operator as ComparisonOperator;
      if (!isSafeLiteral(data.literal_value)) return undefined;
      // The generated samples use one value on each side of the literal.
      // Stay within exact JavaScript integer arithmetic for those samples.
      if (
        typeof data.literal_value === "number" &&
        Number.isInteger(data.literal_value) &&
        Math.abs(data.literal_value) >= Number.MAX_SAFE_INTEGER
      )
        return undefined;
      if (ORDERING_OPERATORS.has(operator)) {
        if (
          data.literal_value === null ||
          typeof data.literal_value === "boolean"
        ) {
          return undefined;
        }
        if (
          typeof data.literal_value === "string" &&
          !isAsciiString(data.literal_value)
        ) {
          return undefined;
        }
      }
      return {
        ...base,
        kind: "comprehension_filter",
        concept_id: "comprehensions",
        data: {
          collection: data.collection,
          target: data.target,
          output_expression: data.output_expression,
          output_access: outputAccess,
          predicate_expression: data.predicate_expression,
          predicate_kind: "comparison",
          access,
          negated: false,
          operator,
          literal_value: data.literal_value,
        },
      };
    }

    return undefined;
  }

  if (raw.kind === "sum_return") {
    if (raw.concept_id !== "functions") return undefined;
    if (!isNonEmptyString(raw.enclosing_scope)) return undefined;
    const data = raw.data;
    if (
      !isNonEmptyString(data.function_name) ||
      data.function_name !== raw.enclosing_scope ||
      !Array.isArray(data.parameters) ||
      !data.parameters.every((p) => typeof p === "string") ||
      !isNonEmptyString(data.argument_expression) ||
      !isFiniteNumber(data.start_value) ||
      !Number.isSafeInteger(data.start_value) ||
      Math.abs(data.start_value) > Number.MAX_SAFE_INTEGER - 16 ||
      !isNonEmptyString(data.iterable) ||
      (data.target !== null && !isNonEmptyString(data.target)) ||
      !isNonEmptyString(data.value_expression)
    ) {
      return undefined;
    }
    // Fail closed when sum_return carries a filter predicate string without structured predicate AST fields.
    if (data.predicate_expression !== null) {
      return undefined;
    }
    const access = parseTargetAccess(data.access);
    if (!access) return undefined;
    if (data.target === null && access.kind !== "name") {
      return undefined;
    }
    return {
      ...base,
      kind: "sum_return",
      concept_id: "functions",
      enclosing_scope: raw.enclosing_scope,
      data: {
        function_name: data.function_name,
        parameters: data.parameters as string[],
        argument_expression: data.argument_expression,
        start_value: data.start_value,
        iterable: data.iterable,
        target: data.target,
        value_expression: data.value_expression,
        predicate_expression: null,
        access,
      },
    };
  }

  if (raw.kind === "membership_return") {
    if (raw.concept_id !== "functions") return undefined;
    if (!isNonEmptyString(raw.enclosing_scope)) return undefined;
    const data = raw.data;
    if (
      !isNonEmptyString(data.function_name) ||
      data.function_name !== raw.enclosing_scope ||
      !Array.isArray(data.parameters) ||
      !data.parameters.every((p) => typeof p === "string") ||
      !isNonEmptyString(data.target) ||
      typeof data.negated !== "boolean" ||
      (data.operator !== "in" && data.operator !== "not in") ||
      (data.operator === "not in") !== data.negated ||
      typeof data.container_kind !== "string" ||
      !MEMBERSHIP_CONTAINER_KINDS.has(
        data.container_kind as MembershipContainerKind,
      )
    ) {
      return undefined;
    }
    const values = parseMembershipValues(data.values);
    if (!values) return undefined;
    return {
      ...base,
      kind: "membership_return",
      concept_id: "functions",
      enclosing_scope: raw.enclosing_scope,
      data: {
        function_name: data.function_name,
        parameters: data.parameters as string[],
        target: data.target,
        operator: data.operator,
        negated: data.negated,
        container_kind: data.container_kind as MembershipContainerKind,
        values,
      },
    };
  }

  if (raw.kind === "ternary_return") {
    if (raw.concept_id !== "functions") return undefined;
    if (!isNonEmptyString(raw.enclosing_scope)) return undefined;
    const data = raw.data;
    if (
      !isNonEmptyString(data.function_name) ||
      data.function_name !== raw.enclosing_scope ||
      !Array.isArray(data.parameters) ||
      !data.parameters.every((p) => typeof p === "string") ||
      !isNonEmptyString(data.condition) ||
      typeof data.negated !== "boolean" ||
      !isSafeLiteral(data.true_value) ||
      !isSafeLiteral(data.false_value)
    ) {
      return undefined;
    }
    return {
      ...base,
      kind: "ternary_return",
      concept_id: "functions",
      enclosing_scope: raw.enclosing_scope,
      data: {
        function_name: data.function_name,
        parameters: data.parameters as string[],
        condition: data.condition,
        negated: data.negated,
        true_value: data.true_value,
        false_value: data.false_value,
      },
    };
  }

  if (raw.kind === "len_return") {
    if (raw.concept_id !== "functions") return undefined;
    if (!isNonEmptyString(raw.enclosing_scope)) return undefined;
    const data = raw.data;
    if (
      !isNonEmptyString(data.function_name) ||
      data.function_name !== raw.enclosing_scope ||
      !Array.isArray(data.parameters) ||
      !data.parameters.every((p) => typeof p === "string") ||
      !isNonEmptyString(data.target)
    ) {
      return undefined;
    }
    return {
      ...base,
      kind: "len_return",
      concept_id: "functions",
      enclosing_scope: raw.enclosing_scope,
      data: {
        function_name: data.function_name,
        parameters: data.parameters as string[],
        target: data.target,
      },
    };
  }

  return undefined;
}

export function selectLessonExecutionFact(
  raw: unknown,
  context: LessonExecutionFactContext,
): ExecutionFact | undefined {
  const fact = parseExecutionFact(raw);
  if (!fact) return undefined;
  if (fact.concept_id !== context.conceptId) return undefined;
  if (context.focusPath && fact.path !== context.focusPath) return undefined;
  if (
    context.focusLine !== undefined &&
    (context.focusLine < fact.start_line || context.focusLine > fact.end_line)
  ) {
    return undefined;
  }
  if (
    context.evidenceIds &&
    fact.evidence_id !== undefined &&
    !context.evidenceIds.includes(fact.evidence_id)
  ) {
    return undefined;
  }
  return fact;
}

export function executionFactKey(
  fact: ExecutionFact,
  extra?: { depth?: string; focusPath?: string; focusLine?: number },
): string {
  return JSON.stringify([
    fact.kind,
    fact.concept_id,
    fact.path,
    fact.start_line,
    fact.end_line,
    fact.evidence_id ?? "",
    fact.expression,
    extra?.depth ?? "",
    extra?.focusPath ?? "",
    extra?.focusLine ?? "",
  ]);
}

export function formatExecutionFactCitation(fact: ExecutionFact): string {
  return fact.start_line === fact.end_line
    ? `${fact.path}:${fact.start_line}`
    : `${fact.path}:${fact.start_line}-${fact.end_line}`;
}

export function formatPythonLiteral(value: unknown): string {
  if (value === null) return "None";
  if (value === true) return "True";
  if (value === false) return "False";
  if (typeof value === "number") return formatNumber(value);
  if (typeof value === "string") return JSON.stringify(value);
  if (Array.isArray(value)) {
    return `[${value.map(formatPythonLiteral).join(", ")}]`;
  }
  if (isRecord(value)) {
    const entries = Object.entries(value).map(
      ([k, v]) => `${JSON.stringify(k)}: ${formatPythonLiteral(v)}`,
    );
    return `{${entries.join(", ")}}`;
  }
  return String(value);
}

function formatNumber(value: number): string {
  return String(value);
}

function evaluateComparison(
  left: boolean | number | string | null,
  operator: ComparisonOperator,
  right: boolean | number | string | null,
): boolean {
  switch (operator) {
    case "==":
      if (typeof left === "boolean" || typeof right === "boolean") {
        // In Python, True == 1 and False == 0, while True != "True".
        if (typeof left === "boolean" && typeof right === "number") {
          return Number(left) === right;
        }
        if (typeof left === "number" && typeof right === "boolean") {
          return left === Number(right);
        }
      }
      return left === right;
    case "!=":
      return !evaluateComparison(left, "==", right);
    case "<":
      return (left as number | string) < (right as number | string);
    case "<=":
      return (left as number | string) <= (right as number | string);
    case ">":
      return (left as number | string) > (right as number | string);
    case ">=":
      return (left as number | string) >= (right as number | string);
  }
}

function accessLabel(access: TargetAccess, target: string): string {
  if (access.kind === "name") return target;
  if (access.kind === "attribute") return `${target}.${access.field}`;
  return `${target}[${JSON.stringify(access.key)}]`;
}

function buildSampleItemRecord(
  access: TargetAccess,
  predicateVal: boolean | number | string | null,
  outputAccess: TargetAccess,
  fallbackId: string,
): {
  value: unknown;
  label: string;
  outputValue: unknown;
  outputLabel: string;
} {
  if (access.kind === "name") {
    const label = formatPythonLiteral(predicateVal);
    return {
      value: predicateVal,
      label,
      outputValue: predicateVal,
      outputLabel: label,
    };
  }

  if (access.kind === "attribute") {
    const fields: string[] = [
      `${access.field}=${formatPythonLiteral(predicateVal)}`,
    ];
    let outputValue: unknown = `<item ${fallbackId}>`;
    let outputLabel = outputValue as string;
    if (outputAccess.kind === "name") {
      outputLabel = `item(${fields.join(", ")})`;
      outputValue = outputLabel;
    } else if (
      outputAccess.kind === "attribute" &&
      outputAccess.field === access.field
    ) {
      outputValue = predicateVal;
      outputLabel = formatPythonLiteral(predicateVal);
    } else if (outputAccess.kind === "attribute") {
      fields.push(`${outputAccess.field}=${JSON.stringify(fallbackId)}`);
      outputValue = fallbackId;
      outputLabel = JSON.stringify(fallbackId);
    } else {
      outputValue = fallbackId;
      outputLabel = JSON.stringify(fallbackId);
    }
    const label = `item(${fields.join(", ")})`;
    return { value: label, label, outputValue, outputLabel };
  }

  // subscript
  const record: Record<string, unknown> = { [access.key]: predicateVal };
  let outputValue: unknown = record;
  let outputLabel = formatPythonLiteral(record);
  if (outputAccess.kind === "subscript") {
    if (outputAccess.key === access.key) {
      outputValue = predicateVal;
      outputLabel = formatPythonLiteral(predicateVal);
    } else {
      record[outputAccess.key] = fallbackId;
      outputValue = fallbackId;
      outputLabel = JSON.stringify(fallbackId);
    }
    outputLabel = formatPythonLiteral(outputValue);
  }
  const label = formatPythonLiteral(record);
  if (outputAccess.kind === "name") {
    outputValue = record;
    outputLabel = label;
  }
  return { value: record, label, outputValue, outputLabel };
}

function buildComprehensionCandidates(
  data: ComprehensionFilterData,
): { predicateVal: boolean | number | string | null; id: string }[] {
  if (data.predicate_kind !== "comparison") {
    return [
      { id: "sample-true", predicateVal: true },
      { id: "sample-false", predicateVal: false },
    ];
  }

  const lit = data.literal_value;
  if (typeof lit === "number") {
    const step = Number.isInteger(lit) ? 1 : 0.5;
    return [
      { id: "below", predicateVal: lit - step },
      { id: "equal", predicateVal: lit },
      { id: "above", predicateVal: lit + step },
    ];
  }
  if (typeof lit === "string") {
    const alt = lit === "other" ? "different" : "other";
    if (ORDERING_OPERATORS.has(data.operator as ComparisonOperator)) {
      const lower = lit.length > 0 && lit[0] > "A" ? "A" : "0";
      const higher = `${lit}z`;
      return [
        { id: "lower", predicateVal: lower },
        { id: "equal", predicateVal: lit },
        { id: "higher", predicateVal: higher },
      ];
    }
    return [
      { id: "match", predicateVal: lit },
      { id: "other", predicateVal: alt },
    ];
  }
  if (typeof lit === "boolean") {
    return [
      { id: "true", predicateVal: true },
      { id: "false", predicateVal: false },
    ];
  }
  // null (None)
  return [
    { id: "none", predicateVal: null },
    { id: "value", predicateVal: "value" },
  ];
}

function buildComprehensionPractice(
  fact: ComprehensionFilterFact,
): Extract<ExecutionFactPracticeModel, { kind: "comprehension_filter" }> {
  const { data } = fact;
  const candidates = buildComprehensionCandidates(data);
  const accessExpr = accessLabel(data.access, data.target);

  const samples: ComprehensionSampleItem[] = candidates.map((cand, index) => {
    const fallbackId = `item_${index + 1}`;
    const built = buildSampleItemRecord(
      data.access,
      cand.predicateVal,
      data.output_access,
      fallbackId,
    );
    let passes: boolean;
    let reason: string;
    if (data.predicate_kind === "comparison" && data.operator !== null) {
      passes = evaluateComparison(
        cand.predicateVal,
        data.operator,
        data.literal_value,
      );
      reason = `${formatPythonLiteral(cand.predicateVal)} ${data.operator} ${formatPythonLiteral(data.literal_value)} evaluates to ${passes ? "True" : "False"}`;
    } else {
      const truthy = Boolean(cand.predicateVal);
      passes = data.negated ? !truthy : truthy;
      reason = data.negated
        ? `not ${formatPythonLiteral(cand.predicateVal)} evaluates to ${passes ? "True" : "False"}`
        : `${formatPythonLiteral(cand.predicateVal)} is ${passes ? "truthy (kept)" : "falsy (filtered out)"}`;
    }

    return {
      id: cand.id,
      label: built.label,
      value: built.value,
      outputValue: built.outputValue,
      outputLabel: built.outputLabel,
      predicateValue: cand.predicateVal,
      passes,
      reason,
    };
  });

  const scenarios: ComprehensionPracticeScenario[] = samples.map((sample) => ({
    id: sample.id,
    label: sample.label,
    prompt: `For sample ${data.target} = ${sample.label}, what happens in the comprehension?`,
    options: [
      { id: "kept", label: `Included (${sample.outputLabel})` },
      { id: "excluded", label: "Filtered out" },
    ],
    correctId: sample.passes ? "kept" : "excluded",
    explanation: sample.passes
      ? `This sample is kept because ${sample.reason}.`
      : `This sample is excluded because ${sample.reason}.`,
    trace: [
      { label: `Sample ${data.target}`, value: sample.label },
      {
        label: `Read ${accessExpr}`,
        value: formatPythonLiteral(sample.predicateValue),
      },
      { label: `Test ${data.predicate_expression}`, value: sample.reason },
      {
        label: "Outcome",
        value: sample.passes
          ? `Emits ${sample.outputLabel}`
          : "Skipped (not added to output list)",
      },
    ],
  }));

  const hint =
    data.predicate_kind === "comparison"
      ? `Check the exact comparison operator (${data.operator}) against ${formatPythonLiteral(data.literal_value)}.`
      : data.negated
        ? `Watch for "not": only samples where ${accessExpr} is falsy are included.`
        : `Only samples where ${accessExpr} is truthy are included.`;

  return {
    kind: "comprehension_filter",
    fact,
    title: "Practice the filter condition",
    citationLabel: formatExecutionFactCitation(fact),
    hint,
    samples,
    scenarios,
    boundaryNote: STATIC_BOUNDARY_NOTE,
  };
}

function formatSumItem(access: TargetAccess, n: number): string {
  if (access.kind === "name") return formatNumber(n);
  if (access.kind === "attribute")
    return `item(${access.field}=${formatNumber(n)})`;
  return `{${JSON.stringify(access.key)}: ${formatNumber(n)}}`;
}

function buildSumDistractors(
  result: number,
  rawSum: number,
  startValue: number,
  values: number[],
): number[] {
  const candidates = new Set<number>();
  if (startValue !== 0 && rawSum !== result) {
    candidates.add(Number(rawSum.toFixed(6)));
  }
  if (values.length > 0) {
    const withoutLast = Number((result - values[values.length - 1]).toFixed(6));
    if (withoutLast !== result) candidates.add(withoutLast);
  }
  candidates.add(Number((result + 1).toFixed(6)));
  candidates.add(Number((result + 2).toFixed(6)));
  candidates.delete(result);
  return Array.from(candidates).slice(0, 2);
}

function buildSumPractice(
  fact: SumReturnFact,
): Extract<ExecutionFactPracticeModel, { kind: "sum_return" }> {
  const { data } = fact;
  const startValue = data.start_value;
  const sampleSets: { id: string; label: string; values: number[] }[] = [
    { id: "pair", label: "Two items", values: [2, 5] },
    { id: "triple", label: "Three items", values: [1, 4, 3] },
    { id: "empty", label: "Empty iterable", values: [] },
  ];

  const scenarios: SumPracticeScenario[] = sampleSets.map((set) => {
    const rawSum = set.values.reduce((acc, n) => acc + n, 0);
    const result = Number((startValue + rawSum).toFixed(6));
    const itemsLabel = `[${set.values.map((n) => formatSumItem(data.access, n)).join(", ")}]`;
    const distractors = buildSumDistractors(
      result,
      rawSum,
      startValue,
      set.values,
    );
    const allChoices = [result, ...distractors].sort((a, b) => a - b);

    const additionSteps =
      set.values.length === 0
        ? `${formatNumber(startValue)} (no items to add)`
        : [formatNumber(startValue), ...set.values.map(formatNumber)].join(
            " + ",
          );

    return {
      id: set.id,
      label: set.label,
      itemsLabel,
      prompt: `With illustrative ${data.iterable} = ${itemsLabel}, what does ${data.function_name}(...) return?`,
      options: allChoices.map((num) => ({
        id: formatNumber(num),
        label: formatNumber(num),
      })),
      correctId: formatNumber(result),
      explanation:
        set.values.length === 0
          ? `With an empty iterable, Python's sum() returns the start value (${formatNumber(startValue)}).`
          : `Starting from ${formatNumber(startValue)} and adding ${set.values.map(formatNumber).join(", ")} gives ${formatNumber(result)}.`,
      trace: [
        { label: `Sample ${data.iterable}`, value: itemsLabel },
        {
          label: "Values passed to sum()",
          value: `[${set.values.map(formatNumber).join(", ")}]`,
        },
        {
          label: "Start value",
          value: formatNumber(startValue),
        },
        {
          label: "Accumulate",
          value: `${additionSteps} = ${formatNumber(result)}`,
        },
      ],
      result,
    };
  });

  const hint =
    startValue !== 0
      ? `Remember the explicit start value of ${formatNumber(startValue)} passed to sum().`
      : "With no explicit start argument, Python's sum() starts from 0 (and returns 0 for an empty iterable).";

  return {
    kind: "sum_return",
    fact,
    title: "Predict the sum return",
    citationLabel: formatExecutionFactCitation(fact),
    hint,
    scenarios,
    boundaryNote: STATIC_BOUNDARY_NOTE,
  };
}

function buildMembershipPractice(
  fact: MembershipReturnFact,
): Extract<ExecutionFactPracticeModel, { kind: "membership_return" }> {
  const { data } = fact;
  const containerLabel = formatMembershipContainer(
    data.container_kind,
    data.values,
  );
  const memberValue = data.values[0];
  const missingValue = pickMissingMembershipCandidate(data.values);

  const sampleCases: {
    id: string;
    label: string;
    candidate: MembershipLiteral;
  }[] = [
    { id: "member", label: "Present value", candidate: memberValue },
    { id: "missing", label: "Absent value", candidate: missingValue },
  ];

  const scenarios: MembershipPracticeScenario[] = sampleCases.map((item) => {
    const isPresent = data.values.some((v) => pythonEqual(v, item.candidate));
    const result = data.negated ? !isPresent : isPresent;
    const candidateLabel = formatPythonLiteral(item.candidate);
    const resultLabel = result ? "True" : "False";

    return {
      id: item.id,
      label: item.label,
      candidateLabel,
      prompt: `With illustrative ${data.target} = ${candidateLabel}, what does ${data.function_name}(...) return?`,
      options: [
        { id: "True", label: "True" },
        { id: "False", label: "False" },
      ],
      correctId: resultLabel,
      explanation: `${candidateLabel} is ${isPresent ? "present in" : "absent from"} ${containerLabel}, so '${data.target} ${data.operator} ${containerLabel}' evaluates to ${resultLabel}.`,
      trace: [
        { label: `Sample ${data.target}`, value: candidateLabel },
        { label: "Container literal", value: containerLabel },
        {
          label: "Membership check",
          value: `${candidateLabel} in ${containerLabel} -> ${isPresent ? "True" : "False"}`,
        },
        ...(data.negated
          ? [
              {
                label: "Negation ('not in')",
                value: `not ${isPresent ? "True" : "False"} -> ${resultLabel}`,
              },
            ]
          : []),
      ],
      result,
    };
  });

  const hint = data.negated
    ? "Notice the 'not in' operator: it returns True when the value is absent from the literal container and False when present."
    : "The 'in' operator returns True when the value equals any element in the literal container, and False otherwise.";

  return {
    kind: "membership_return",
    fact,
    title: "Predict the membership return",
    citationLabel: formatExecutionFactCitation(fact),
    hint,
    scenarios,
    boundaryNote: STATIC_BOUNDARY_NOTE,
  };
}

function buildTernaryPractice(
  fact: TernaryReturnFact,
): Extract<ExecutionFactPracticeModel, { kind: "ternary_return" }> {
  const { data } = fact;
  const trueLabel = formatPythonLiteral(data.true_value);
  const falseLabel = formatPythonLiteral(data.false_value);
  const optionLabels =
    trueLabel === falseLabel ? [trueLabel] : [trueLabel, falseLabel];
  const options: PracticeOption[] = optionLabels.map((label) => ({
    id: label,
    label,
  }));
  const testExpr = data.negated ? `not ${data.condition}` : data.condition;

  const sampleCases: {
    id: string;
    label: string;
    inputBool: boolean;
  }[] = [
    { id: "truthy", label: "Truthy input", inputBool: true },
    { id: "falsy", label: "Falsy input", inputBool: false },
  ];

  const scenarios: TernaryPracticeScenario[] = sampleCases.map((item) => {
    const condResult = data.negated ? !item.inputBool : item.inputBool;
    const result = condResult ? data.true_value : data.false_value;
    const resultLabel = formatPythonLiteral(result);
    const inputLabel = item.inputBool ? "True" : "False";

    return {
      id: item.id,
      label: item.label,
      inputLabel,
      prompt: `With illustrative ${data.condition} = ${inputLabel}, what does ${data.function_name}(...) return?`,
      options,
      correctId: resultLabel,
      explanation: `With ${data.condition} = ${inputLabel}, '${testExpr}' is ${condResult ? "True" : "False"}, so the ${condResult ? "if" : "else"} branch returns ${resultLabel}.`,
      trace: [
        { label: `Sample ${data.condition}`, value: inputLabel },
        {
          label: "Condition check",
          value: `${testExpr} -> ${condResult ? "True" : "False"}`,
        },
        {
          label: "Selected branch",
          value: condResult
            ? `if branch -> ${trueLabel}`
            : `else branch -> ${falseLabel}`,
        },
      ],
      result,
    };
  });

  const hint = data.negated
    ? `Watch the 'not' in '${testExpr}': when ${data.condition} is True, the else branch (${falseLabel}) runs.`
    : `Evaluate '${data.condition}' first: True picks ${trueLabel}, False picks ${falseLabel}.`;

  return {
    kind: "ternary_return",
    fact,
    title: "Predict the conditional return",
    citationLabel: formatExecutionFactCitation(fact),
    hint,
    scenarios,
    boundaryNote: STATIC_BOUNDARY_NOTE,
  };
}

function buildLenPractice(
  fact: LenReturnFact,
): Extract<ExecutionFactPracticeModel, { kind: "len_return" }> {
  const { data } = fact;
  const sampleSets: { id: string; label: string; items: string[] }[] = [
    { id: "empty", label: "Empty list", items: [] },
    { id: "two", label: "Two items", items: ['"a"', '"b"'] },
    { id: "three", label: "Three items", items: ['"x"', '"y"', '"z"'] },
  ];

  const scenarios: LenPracticeScenario[] = sampleSets.map((set) => {
    const result = set.items.length;
    const itemsLabel = `[${set.items.join(", ")}]`;
    const choices = Array.from(
      new Set([
        result,
        result + 1,
        Math.max(0, result - 1),
        result === 0 ? 2 : 0,
      ]),
    )
      .slice(0, 3)
      .sort((a, b) => a - b);

    return {
      id: set.id,
      label: set.label,
      itemsLabel,
      prompt: `With illustrative ${data.target} = ${itemsLabel}, what does ${data.function_name}(...) return?`,
      options: choices.map((n) => ({ id: String(n), label: String(n) })),
      correctId: String(result),
      explanation: `Python's len() counts elements in ${itemsLabel} (0-based indexing does not change the count), returning ${result}.`,
      trace: [
        { label: `Sample ${data.target}`, value: itemsLabel },
        {
          label: "Count elements",
          value: `len(${itemsLabel}) -> ${result}`,
        },
      ],
      result,
    };
  });

  return {
    kind: "len_return",
    fact,
    title: "Predict the length return",
    citationLabel: formatExecutionFactCitation(fact),
    hint: "len() returns the total number of elements, not the last index (an empty list has length 0).",
    scenarios,
    boundaryNote: STATIC_BOUNDARY_NOTE,
  };
}

export function buildExecutionFactPractice(
  raw: unknown,
  context?: LessonExecutionFactContext,
): ExecutionFactPracticeModel | undefined {
  const fact = context
    ? selectLessonExecutionFact(raw, context)
    : parseExecutionFact(raw);
  if (!fact) return undefined;

  if (fact.kind === "comprehension_filter") {
    return buildComprehensionPractice(fact);
  }
  if (fact.kind === "membership_return") {
    return buildMembershipPractice(fact);
  }
  if (fact.kind === "ternary_return") {
    return buildTernaryPractice(fact);
  }
  if (fact.kind === "len_return") {
    return buildLenPractice(fact);
  }
  return buildSumPractice(fact);
}
