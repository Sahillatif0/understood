export type Comparison =
  | { operand: string; operator: "<" | ">" | "<=" | ">="; target: number }
  | { operand: string; operator: "==" | "===" | "!=" | "!=="; target: string };

export function comparisonCases({ operator, target }: Comparison) {
  switch (operator) {
    case "<":
    case ">":
    case "<=":
    case ">=":
      return [target - 1, target, target + 1].map((input) => ({
        input,
        result: {
          "<": input < target,
          ">": input > target,
          "<=": input <= target,
          ">=": input >= target,
        }[operator],
      }));
    case "==":
    case "===":
    case "!=":
    case "!==":
      return [target, target === "other" ? "different" : "other"].map(
        (input) => ({
          input,
          result: operator.startsWith("!")
            ? input !== target
            : input === target,
        }),
      );
  }
}

export function comparisonHint(
  { operator, target }: Comparison,
  wrongChoice?: string,
) {
  switch (wrongChoice) {
    case "The value of the left operand":
      return "The left side supplies an input. The comparison returns True or False.";
    case "The comparison throws an error":
      return "Both inputs have the same type here. Comparing them produces a Boolean, even when the condition fails.";
    case "True":
    case "False":
      if (typeof target === "string") {
        return operator.startsWith("!")
          ? `You chose ${wrongChoice}. The strings match, but ${operator} asks whether they differ.`
          : `You chose ${wrongChoice}. The strings match, and ${operator} checks for a match.`;
      }
      return operator.includes("=")
        ? `You chose ${wrongChoice}. The equals sign in ${operator} includes the boundary ${target}.`
        : `You chose ${wrongChoice}. The strict comparison ${operator} excludes the boundary ${target}.`;
    default:
      return null;
  }
}
