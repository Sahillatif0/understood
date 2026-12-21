const filter =
  /^\s*return \[([A-Za-z_]\w*) for \1 in ([A-Za-z_]\w*) if (not )?\1\[(['"])([A-Za-z_]\w*)\4\]\]\s*$/;
const collection = /^\s*return ([A-Za-z_]\w*)\s*$/;

export function collectionFilter(source: string) {
  for (const line of source.split("\n")) {
    const match = filter.exec(line);
    if (match)
      return { collection: match[2], field: match[5], negated: !!match[3] };
  }
}

type CollectionFilter = NonNullable<ReturnType<typeof collectionFilter>>;

export function filterBehavior({ field, negated }: CollectionFilter) {
  return `Returns entries where ${field} is ${negated ? "falsy" : "truthy"}.`;
}

export function filterChange(diff: string) {
  if (!diff) return;
  const lines = diff
    .split("\n")
    .filter((line) => line.startsWith("+") || line.startsWith("-"));
  const before = lines.filter(
    (line) => line.startsWith("-") && !line.startsWith("---"),
  );
  const after = lines.filter(
    (line) => line.startsWith("+") && !line.startsWith("+++"),
  );
  if (before.length !== 1 || after.length !== 1) return;
  const earlier = collectionFilter(before[0].slice(1));
  const current = collectionFilter(after[0].slice(1));
  if (
    current &&
    !earlier &&
    collection.exec(before[0].slice(1))?.[1] === current.collection
  ) {
    return {
      title: `Added a filter on ${current.field.replaceAll("_", " ")}`,
      before: `Returns ${current.collection} directly.`,
      after: filterBehavior(current),
    };
  }
  if (
    !earlier ||
    !current ||
    earlier.collection !== current.collection ||
    earlier.field !== current.field ||
    earlier.negated === current.negated
  )
    return;
  return {
    title: `Reversed the ${current.field.replaceAll("_", " ")} filter`,
    before: filterBehavior(earlier),
    after: filterBehavior(current),
  };
}

export function sourceBehavior(source: string) {
  const predicate = collectionFilter(source);
  if (predicate) return filterBehavior(predicate);
  const route =
    /^\s*@\w+\.(get|post|put|patch|delete)\((['"])(\/[^'"\n]*)\2\)/im.exec(
      source,
    );
  if (route) return `Handles ${route[1].toUpperCase()} ${route[3]}.`;
  const returned = source
    .split("\n")
    .flatMap((line) => collection.exec(line)?.[1] ?? []);
  if (returned.length === 1) return `Returns ${returned[0]}.`;
}

export function settingsGate(source: string) {
  const check =
    /^[ \t]*const\s*\{\s*(\w+(?:\s*,\s*\w+){1,4})\s*}\s*=\s*process\.env\s*;\s*if\s*\((!\w+(?:\s*\|\|\s*!\w+)+)\)\s*\{\s*return \{\s*status:\s*["']error["'][^}]*}\s*;\s*}\s*(?:const [^\n]+\n\s*)?try\s*\{[\s\S]*?await fetch\(/m.exec(
      source,
    );
  if (!check) return;
  const configured = check[1].split(/\s*,\s*/);
  const checked = check[2].split(/\s*\|\|\s*/).map((key) => key.slice(1));
  if (
    checked.length === new Set(checked).size &&
    checked.every((key) => configured.includes(key))
  )
    return checked;
}

export function connectedJourney<
  Step extends {
    id: string;
    evidence: { path: string; symbol_name?: string | null }[];
  },
>(
  steps: Step[],
  entry: string | null | undefined,
  edges: {
    source: string;
    target: string;
    path?: string;
    target_path?: string;
    kind: string;
    provenance: string;
  }[],
): Step[] {
  const locate = (name: string, path?: string) => {
    const matches = steps.filter((step) =>
      step.evidence.some(
        (item) => item.symbol_name === name && (!path || item.path === path),
      ),
    );
    return matches.length === 1 ? matches[0] : undefined;
  };
  const root = entry && locate(entry);
  if (!root) return steps;
  const pairs = edges
    .filter(
      (edge) =>
        (edge.kind === "calls" || edge.kind === "persisted_work") &&
        edge.provenance !== "unresolved",
    )
    .map((edge) => ({
      from: locate(edge.source, edge.path),
      to: locate(edge.target, edge.target_path),
    }));
  const visited = new Set([root.id]);
  for (const current of visited) {
    for (const { from, to } of pairs) {
      if (from?.id === current && to) visited.add(to.id);
    }
  }
  return visited.size > 1
    ? steps.filter((step) => visited.has(step.id))
    : steps;
}

export type TeachingObservationKind =
  | "settings-gate"
  | "form-submit"
  | "job-202"
  | "claim-work"
  | "not-found-404"
  | "string-normalization"
  | "external-fetch"
  | "type-guard-400"
  | "number-total";

export type TeachingObservation = {
  kind: TeachingObservationKind;
  title: string;
  simple: string;
  detailed: string;
  settings?: string[];
  experiment?: "string-normalization" | "number-total";
};

export function teachingObservations(source: string): TeachingObservation[] {
  const results: TeachingObservation[] = [];
  const settings = settingsGate(source);
  if (settings) {
    results.push({
      kind: "settings-gate",
      title: "Check the delivery setup",
      settings,
      simple:
        "If any required setting is missing, this step stops before contacting the outside service.",
      detailed:
        "The code reads configuration, returns an error for a missing value, then attempts an external request if it gets past that check. An attempted request does not establish delivery.",
    });
  }
  if (
    /onSubmit=\{\s*\(/.test(source) &&
    /new FormData\(/.test(source) &&
    /await \w+\(data\)/.test(source)
  ) {
    results.push({
      kind: "form-submit",
      title: "Collect what the visitor entered",
      simple:
        "Pressing submit gathers the fields and hands them to the function that processes the submission.",
      detailed:
        "The submit callback builds FormData and awaits a result. Field checks and delivery need separate source evidence.",
    });
  }
  if (
    /status_code\s*=\s*202\b/.test(source) &&
    /return \w+\([^\n]*\bjob_id\s*=/.test(source)
  ) {
    results.push({
      kind: "job-202",
      title: "Give the caller a tracking number",
      simple:
        "The caller gets a reference to the work so it can check on it later.",
      detailed:
        "The endpoint returns HTTP 202 with a job identifier. This response establishes acceptance, while completion depends on subsequent processing.",
    });
  }
  if (
    /\.with_for_update\(/.test(source) &&
    /\.status\s*=\s*["']running["']/.test(source)
  ) {
    results.push({
      kind: "claim-work",
      title: "Claim work to process",
      simple: "A worker can take a waiting job and mark it as in progress.",
      detailed:
        "The lookup locks a selected row and updates its status to running. This source cannot confirm any particular job ran.",
    });
  }
  if (
    /if\s*\(!\w+\)\s*return \w+\.status\(404\)\.json\(/.test(source) &&
    /return \w+\.json\(/.test(source)
  ) {
    results.push({
      kind: "not-found-404",
      title: "Return a result or say it was not found",
      simple:
        "When the lookup finds something, the caller gets the result. When it finds nothing, the caller gets a not-found message.",
      detailed:
        "An early return sends HTTP 404 for a falsy lookup value. The following response sends JSON for the other path.",
    });
  }
  if (
    /^[ \t]*return [\w$]+\.trim\(\)\.toLowerCase\(\)[ \t]*;?[ \t]*\r?$/m.test(
      source,
    )
  ) {
    results.push({
      kind: "string-normalization",
      title: "Clean up the label",
      experiment: "string-normalization",
      simple:
        "For a string, the code removes extra space at the ends, then makes the letters lowercase.",
      detailed:
        "This transformation applies two string methods in order. It retains interior whitespace.",
    });
  }
  if (/^[ \t]*(?:const|let) [\w$]+\s*=\s*await fetch\(/m.test(source)) {
    results.push({
      kind: "external-fetch",
      title: "Ask another service",
      simple:
        "The code attempts a request to another service. The indexed source does not establish what that service returns.",
      detailed:
        "This boundary awaits a fetch response. Deployment settings and that service's implementation are outside this evidence.",
    });
  }
  if (
    /^[ \t]*if \(typeof [\w$]+ !== ['"]string['"]\) return \w+\.sendStatus\(400\)/m.test(
      source,
    )
  ) {
    results.push({
      kind: "type-guard-400",
      title: "Check the incoming value",
      simple:
        "If the supplied value is not text, the handler stops and returns a bad-request response.",
      detailed:
        "The early return sends HTTP 400 when the type check fails. The remaining code is only reached when that check passes.",
    });
  }
  if (/^[ \t]*return sum\([\w]+\)\s*$/m.test(source)) {
    results.push({
      kind: "number-total",
      title: "Find the total",
      experiment: "number-total",
      simple:
        "Think of two piles. Put 3 items and 4 items together and you have 7. With ordinary whole numbers and standard addition, the result is one total.",
      detailed:
        "A call to sum performs the reduction. What happens for unexpected inputs depends on the inputs and the resolved implementation.",
    });
  }
  return results;
}

export function teachingObservation(
  source: string,
): TeachingObservation | undefined {
  return teachingObservations(source)[0];
}
