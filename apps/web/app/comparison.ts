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
