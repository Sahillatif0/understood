/* Curated examples. A model may select an ID, never supply states or transitions. */
export type Scene = {
  title: string;
  question: string;
  states: readonly [string, string, string];
  actions: readonly [string, string];
  outcome: string;
  alternate: string;
  analogy: string;
  technical: string;
};
export const scenes = {
  request: {
    title: "Follow a request",
    question: "Can the handler continue if the input is invalid?",
    states: ["Request arrives", "Validate input", "Handler runs"],
    actions: ["Send valid input", "Send invalid input"],
    outcome: "The valid input reaches the handler.",
    alternate: "Validation returns an error before the handler runs.",
    analogy:
      "A front desk checks a form before passing it to the right person.",
    technical:
      "This example puts validation before the handler. Real routing and middleware order depend on the application.",
  },
  filter: {
    title: "Sort a collection",
    question: "Does an item that fails the test get into the output?",
    states: ["Read an item", "Apply the rule", "Add to output"],
    actions: ["Use a matching item", "Use a nonmatching item"],
    outcome: "The match is included.",
    alternate: "The item remains in the input but is omitted from the output.",
    analogy:
      "A sieve separates items by a rule. It does not delete the things it separates.",
    technical:
      "Filtering selects a subset. A new collection may retain references to the original items.",
  },
  access: {
    title: "Check permission",
    question: "Can a signed-in reader edit a document?",
    states: ["Signed-in identity", "Check edit permission", "Allow edit"],
    actions: ["Use an editor", "Use a reader"],
    outcome: "The editor has permission.",
    alternate: "The reader is recognized but lacks edit permission.",
    analogy:
      "A badge identifies a visitor. A separate rule decides which doors it opens.",
    technical:
      "Authentication establishes identity. Authorization determines whether that identity may perform an action.",
  },
  storage: {
    title: "Save and restart",
    question: "Can the record be retrieved after restart?",
    states: ["Create record", "Restart process", "Retrieve record"],
    actions: ["Save to durable storage", "Keep in process memory"],
    outcome: "The saved record survives.",
    alternate: "The restarted process has no copy of the in-memory record.",
    analogy:
      "Writing a note in a notebook survives leaving the room. Holding it in your head may not.",
    technical:
      "This example assumes a completed durable write and no cache. Real durability depends on the store and configuration.",
  },
  queue: {
    title: "Hand off a job",
    question: "Does every job reach the published state?",
    states: ["Queued", "Worker claims job", "Publish result"],
    actions: ["Process successfully", "Fail while processing"],
    outcome: "The worker publishes the completed result.",
    alternate: "The worker marks this attempt failed and publishes no result.",
    analogy:
      "An order ticket waits until a cook picks it up. A ticket itself does not mean dinner is ready.",
    technical:
      "The producer and consumer operate separately. This example assumes no retry or duplicate job semantics.",
  },
  compare: {
    title: "Compare two rules",
    question: "Does an input of five pass both rules?",
    states: ["Input is 5", "Evaluate threshold", "Include the input"],
    actions: ["Use 5 or higher", "Use higher than 5"],
    outcome: "Five satisfies the inclusive threshold.",
    alternate: "Five equals the threshold and so fails the strict comparison.",
    analogy:
      "Compare a sign saying “ages five and up” with one saying “older than five.”",
    technical:
      "The distinction is the boundary condition in >= versus >. Test the threshold itself.",
  },
  cache: {
    title: "Look up a saved result",
    question: "When does the computation have to run?",
    states: ["Request value", "Look up cache key", "Reuse valid value"],
    actions: ["Use matching cached input", "Change the input"],
    outcome: "The existing value is reused.",
    alternate:
      "The changed key misses the cache and triggers computation in this example.",
    analogy:
      "Check whether you already solved the same worksheet before doing the work again.",
    technical:
      "A cache key must capture the inputs that affect the result. This example uses exact-key matching.",
  },
  recovery: {
    title: "Keep a previous result after a failure",
    question: "Which result is visible if preparation fails?",
    states: ["Keep result A visible", "Prepare result B", "Switch to result B"],
    actions: ["Finish preparation", "Interrupt preparation"],
    outcome: "Readers see B after it is complete.",
    alternate: "Readers continue to see A because no new result was published.",
    analogy:
      "Edit a draft privately before replacing the copy on the noticeboard.",
    technical:
      "The example assumes a publication boundary. Real atomicity requires evidence of transaction or replacement guarantees.",
  },
} as const satisfies Record<string, Scene>;
export type ExperienceId = keyof typeof scenes;
const alternateDestinations: Record<ExperienceId, string> = {
  request: "Return validation error",
  filter: "Leave item out",
  access: "Deny edit",
  storage: "No saved record",
  queue: "Mark attempt failed",
  compare: "Exclude the input",
  cache: "Compute the changed input",
  recovery: "Keep result A",
};
export function experienceId(value: unknown): ExperienceId | undefined {
  return typeof value === "string" && Object.hasOwn(scenes, value)
    ? (value as ExperienceId)
    : undefined;
}
export function chooseExperience(
  subject: string,
  intent: string,
): ExperienceId {
  const text = `${intent} ${subject}`.toLowerCase();
  if (/authoriz|permission|credential|authenticat/.test(text)) return "access";
  if (/cache|memoiz/.test(text)) return "cache";
  if (/retry|recover|failure|rollback|atomic/.test(text)) return "recovery";
  if (/queue|worker|job|async/.test(text)) return "queue";
  if (/filter|predicate|comprehension/.test(text)) return "filter";
  if (/persist|store|database|sql/.test(text)) return "storage";
  if (/chang|compar|diff/.test(text)) return "compare";
  return "request";
}
export function sceneState(id: ExperienceId, branch: 0 | 1, step: 0 | 1 | 2) {
  const scene = scenes[id];
  return step === 2 && branch === 1
    ? alternateDestinations[id]
    : scene.states[step];
}
