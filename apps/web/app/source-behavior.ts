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
