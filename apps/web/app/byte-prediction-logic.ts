/** A bounded educational example, not an interpreter for repository code. */
export function supportsBinarySizeExample(
  source: string,
  parameters: string[],
): boolean {
  return (
    parameters.includes("binary") &&
    /\b1024\b/.test(source) &&
    /\b1000\b/.test(source) &&
    /["']KiB["']/.test(source) &&
    /\bbinary\b/.test(source)
  );
}

export function binarySizeExample(value: number): {
  answer: string;
  alternative: string;
} {
  const bytes = Math.max(0, Math.min(2048, Math.trunc(value)));
  if (bytes < 1024)
    return {
      answer: `${bytes} ${bytes === 1 ? "Byte" : "Bytes"}`,
      alternative: `${(bytes / 1000).toFixed(1)} kB`,
    };
  // Round exact halfway values to even, as common Python formatters do.
  const scaled = (bytes * 10) / 1024;
  const lower = Math.floor(scaled);
  const rounded =
    scaled - lower === 0.5
      ? lower % 2 === 0
        ? lower
        : lower + 1
      : Math.round(scaled);
  return {
    answer: `${(rounded / 10).toFixed(1)} KiB`,
    alternative: `${(bytes / 1000).toFixed(1)} kB`,
  };
}
