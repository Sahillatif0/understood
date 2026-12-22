import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";

function transpile(relativePath, replacements) {
  const source = readFileSync(new URL(relativePath, import.meta.url), "utf8");
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
    },
  });
  let code = outputText;
  for (const [from, to] of replacements) {
    assert.ok(
      code.includes(from),
      `Expected to replace ${JSON.stringify(from)} in ${relativePath}`,
    );
    code = code.replace(from, to);
  }
  return `data:text/javascript;base64,${Buffer.from(code).toString("base64")}`;
}

const jsxRuntimeStub = `
const _jsx = (type, props) => ({ type, props: props ?? {} });
const _jsxs = _jsx;
`;

const masteryUrl = transpile("../app/mastery-evidence-panel.tsx", [
  [
    'import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";',
    jsxRuntimeStub,
  ],
  [
    'import { useQuery } from "@tanstack/react-query";',
    "const useQuery = (opts) => opts;",
  ],
  ['import { api } from "./api";', "const api = async () => null;"],
]);

const learningPathUrl = transpile("../app/learning-path.tsx", [
  [
    'import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";',
    jsxRuntimeStub,
  ],
  [
    'import { useQuery } from "@tanstack/react-query";',
    "const useQuery = () => globalThis.__learningPathQueryState;",
  ],
  ['import { api } from "./api";', "const api = async () => null;"],
  ['"./mastery-evidence-panel"', JSON.stringify(masteryUrl)],
]);

const { LearningPath } = await import(learningPathUrl);

function collectNodes(node, predicate, out = []) {
  if (node == null || typeof node === "boolean") return out;
  if (Array.isArray(node)) {
    for (const child of node) collectNodes(child, predicate, out);
    return out;
  }
  if (typeof node === "object" && "type" in node && "props" in node) {
    if (predicate(node)) out.push(node);
    collectNodes(node.props.children, predicate, out);
  }
  return out;
}

function textOf(node) {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (typeof node === "object" && "props" in node) {
    return textOf(node.props.children);
  }
  return "";
}

function renderWithData(data, overrides = {}) {
  const chosen = [];
  const opened = [];
  globalThis.__learningPathQueryState = {
    isPending: false,
    error: null,
    data,
  };
  const tree = LearningPath({
    base: "/api/v1/repositories/repo/versions/v1",
    choose: (focus) => chosen.push(focus),
    open: (path, line) => opened.push({ path, line }),
    ...overrides,
  });
  return { tree, chosen, opened };
}

test("single example renders 'View source example', explanation, and navigates via choose", () => {
  const { tree, chosen } = renderWithData({
    tracks: [
      {
        id: "core",
        name: "Core",
        topics: [
          {
            id: "functions",
            name: "Functions",
            description: "Call reusable code.",
            prerequisites: [],
            state: "encountered",
            source: { path: "app/z.py", line: 3 },
            examples: [
              {
                path: "app/z.py",
                line: 3,
                explanation: "Defines a function.",
              },
            ],
          },
        ],
      },
    ],
  });

  const details = collectNodes(tree, (n) => n.type === "details");
  assert.equal(details.length, 1);

  const summary = collectNodes(details[0], (n) => n.type === "summary");
  assert.equal(summary.length, 1);
  assert.equal(textOf(summary[0]), "View source example");

  const explanations = collectNodes(
    details[0],
    (n) => n.type === "p" && n.props.className === "text-sm text-muted",
  );
  assert.equal(explanations.length, 1);
  assert.equal(textOf(explanations[0]), "Defines a function.");

  const exampleButtons = collectNodes(
    details[0],
    (n) => n.type === "button" && n.props.className === "lesson-citation",
  );
  assert.equal(exampleButtons.length, 1);
  assert.equal(textOf(exampleButtons[0]), "app/z.py:3");
  assert.equal(
    exampleButtons[0].props["aria-label"],
    "Open Functions example at app/z.py:3",
  );

  exampleButtons[0].props.onClick();
  assert.deepEqual(chosen, [{ id: "functions", path: "app/z.py", line: 3 }]);
});

test("multiple examples render 'Choose another example' and only non-blank explanations", () => {
  const { tree, chosen } = renderWithData({
    tracks: [
      {
        id: "core",
        name: "Core",
        topics: [
          {
            id: "functions",
            name: "Functions",
            description: "Call reusable code.",
            prerequisites: [],
            state: "explored",
            source: { path: "app/z.py", line: 3 },
            examples: [
              {
                path: "app/z.py",
                line: 3,
                explanation: "  Primary definition.  ",
              },
              { path: "app/b.py", line: 12, explanation: "" },
              { path: "app/c.py", line: 24, explanation: "   " },
              { path: "app/d.py", line: 36 },
            ],
          },
        ],
      },
    ],
  });

  const details = collectNodes(tree, (n) => n.type === "details");
  assert.equal(details.length, 1);

  const summary = collectNodes(details[0], (n) => n.type === "summary");
  assert.equal(textOf(summary[0]), "Choose another example");

  const items = collectNodes(details[0], (n) => n.type === "li");
  assert.equal(items.length, 4);

  const descriptions = items.map((item) =>
    collectNodes(
      item,
      (n) => n.type === "p" && n.props.className === "text-sm text-muted",
    ).map(textOf),
  );
  assert.deepEqual(descriptions, [["Primary definition."], [], [], []]);

  const buttons = collectNodes(
    details[0],
    (n) => n.type === "button" && n.props.className === "lesson-citation",
  );
  buttons[3].props.onClick();
  assert.deepEqual(chosen, [{ id: "functions", path: "app/d.py", line: 36 }]);
});

test("topics without examples omit details and still navigate via topic and project section buttons", () => {
  const { tree, chosen, opened } = renderWithData({
    project_sections: [
      {
        id: "entry",
        name: "Entry points",
        entries: [
          {
            id: "main",
            name: "Main",
            description: "Starts the app.",
            source: { path: "app/main.py", line: 1 },
            surface: "entry",
          },
        ],
      },
    ],
    tracks: [
      {
        id: "core",
        name: "Core",
        topics: [
          {
            id: "vars",
            name: "Variables",
            description: "Store values.",
            prerequisites: [],
            state: "encountered",
            source: { path: "app/vars.py", line: 5 },
          },
          {
            id: "empty",
            name: "Empty examples",
            description: "No examples array items.",
            prerequisites: [],
            state: "encountered",
            source: { path: "app/empty.py", line: 8 },
            examples: [],
          },
        ],
      },
    ],
  });

  assert.equal(collectNodes(tree, (n) => n.type === "details").length, 0);

  const buttons = collectNodes(tree, (n) => n.type === "button");
  buttons[0].props.onClick();
  buttons[1].props.onClick();

  assert.deepEqual(opened, [{ path: "app/main.py", line: 1 }]);
  assert.deepEqual(chosen, [{ id: "vars", path: "app/vars.py", line: 5 }]);
});
