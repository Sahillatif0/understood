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

export function teachingObservation(source: string) {
  if (/^[ \t]*return [\w$]+\.trim\(\)\.toLowerCase\(\)\s*;?$/m.test(source)) {
    return {
      title: "Clean up the label",
      experiment: "string-normalization" as const,
      simple:
        "For a string, the code removes extra space at the ends, then makes the letters lowercase.",
      detailed:
        "This transformation applies two string methods in order. It retains interior whitespace.",
    };
  }
  if (/^[ \t]*(?:const|let) [\w$]+\s*=\s*await fetch\(/m.test(source)) {
    return {
      title: "Ask another service",
      simple:
        "The code attempts a request to another service. The indexed source does not establish what that service returns.",
      detailed:
        "This boundary awaits a fetch response. Deployment settings and that service's implementation are outside this evidence.",
    };
  }
  if (
    /^[ \t]*if \(typeof [\w$]+ !== ['"]string['"]\) return \w+\.sendStatus\(400\)/m.test(
      source,
    )
  ) {
    return {
      title: "Check the incoming value",
      simple:
        "If the supplied value is not text, the handler stops and returns a bad-request response.",
      detailed:
        "The early return sends HTTP 400 when the type check fails. The remaining code is only reached when that check passes.",
    };
  }
  if (/^[ \t]*return sum\([\w]+\)\s*$/m.test(source)) {
    return {
      title: "Find the total",
      experiment: "number-total" as const,
      simple:
        "Think of two piles. Put 3 items and 4 items together and you have 7. With ordinary whole numbers and standard addition, the result is one total.",
      detailed:
        "A call to sum performs the reduction. What happens for unexpected inputs depends on the inputs and the resolved implementation.",
    };
  }
}
