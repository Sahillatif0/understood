export type SweepProgress = {
  completed: number;
  total: number;
  requests: number;
  message: string;
};

type DiscoveryResult = {
  scope?: string;
  interpretation?: {
    status: string;
    data?: unknown;
    coverage?: { batch: number };
  };
};

/** Sequential and explicitly requested. Never retries or changes provider. */
export async function sweepDiscovery<T extends DiscoveryResult>({
  scope,
  total,
  generate,
  read,
  analyze,
  save,
  stopped,
  progress,
}: {
  scope: string;
  total: number;
  generate: boolean;
  read: (sample: number, fresh: boolean) => Promise<T>;
  analyze: (sample: number) => Promise<T>;
  save: (sample: number, result: T) => void;
  stopped: () => boolean;
  progress: (state: SweepProgress) => void;
}) {
  if (!Number.isSafeInteger(total) || total < 1 || total > 100)
    throw new RangeError("The source sample count is invalid.");
  let completed = 0;
  let requests = 0;
  let message = generate
    ? "Reading the first source sample…"
    : "Opening saved suggestions…";
  const report = () => progress({ completed, total, requests, message });
  const matches = (result: T, sample: number) =>
    result.scope === scope && result.interpretation?.coverage?.batch === sample;
  report();
  for (let sample = 0; sample < total; sample++) {
    if (stopped()) {
      message = "Stopped. Saved suggestions remain available.";
      break;
    }
    let result = await read(sample, !generate);
    if (stopped()) {
      message = "Stopped. Saved suggestions remain available.";
      break;
    }
    if (!matches(result, sample)) {
      message =
        "Analysis stopped because the selected source area could not be verified.";
      break;
    }
    if (generate && !result.interpretation?.data) {
      if (result.interpretation?.status === "unavailable") {
        message =
          "Discovery is unavailable. Check provider and source-sharing settings.";
        break;
      }
      message = `Analyzing source sample ${sample + 1}…`;
      requests++;
      report();
      result = await analyze(sample);
      if (!matches(result, sample)) {
        message =
          "Analysis stopped because the selected source area could not be verified.";
        break;
      }
    }
    save(sample, result);
    if (generate && !result.interpretation?.data) {
      message =
        "Analysis stopped because this sample could not be completed. No automatic retry was made.";
      break;
    }
    completed++;
    message = generate
      ? "Reviewing the next source sample…"
      : "Opening saved suggestions…";
    report();
  }
  if (completed === total)
    message = generate
      ? "Finished the available samples. Review each suggestion against its source."
      : "Finished looking for saved suggestions. No AI requests were made.";
  report();
}
