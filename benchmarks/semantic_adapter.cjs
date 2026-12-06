// Offline benchmark only. The target supplies data to a virtual language-service host.
const ts = require("../apps/web/node_modules/typescript");
const { posix } = require("node:path");

const ROOT = "/snapshot/";
const validPath = (path) =>
  typeof path === "string" && path.length <= 160 &&
  /^[\w@.-]+(?:\/[\w@.-]+)*$/.test(path) &&
  !path.split("/").some((part) => part === "." || part === "..");

function analyze({ files, queries, aliases = {} }) {
  const content = new Map();
  for (const [path, source] of Object.entries(files)) {
    if (!validPath(path) || typeof source !== "string" || !/\.[cm]?[jt]sx?$/.test(path)) {
      throw new Error("Virtual source path is unsupported.");
    }
    content.set(ROOT + path, source);
  }
  if (content.size > 200 || queries.length > 60) throw new Error("Probe exceeds limits.");
  for (const [pattern, values] of Object.entries(aliases)) {
    if (!validPath(pattern.replace("*", "x")) || !Array.isArray(values) ||
        values.some((path) => !validPath(path.replace("*", "x")))) {
      throw new Error("Alias escapes the snapshot.");
    }
  }
  const directories = new Set([ROOT.slice(0, -1)]);
  for (const path of content.keys()) {
    let parent = posix.dirname(path);
    while (parent.startsWith(ROOT)) {
      directories.add(parent);
      parent = posix.dirname(parent);
    }
  }
  const host = {
    getCurrentDirectory: () => ROOT,
    getCompilationSettings: () => ({
      baseUrl: ROOT, paths: aliases, noLib: true, allowJs: true,
      types: [], typeRoots: [], plugins: [], moduleResolution: ts.ModuleResolutionKind.Node10,
    }),
    getDefaultLibFileName: () => ROOT + "no-lib.d.ts",
    getScriptFileNames: () => [...content.keys()],
    getScriptVersion: () => "0",
    fileExists: (path) => content.has(path),
    readFile: (path) => content.get(path),
    directoryExists: (path) => directories.has(path.replace(/\/$/, "")),
    getDirectories: () => [],
    realpath: (path) => path,
    getScriptSnapshot: (path) => content.has(path)
      ? ts.ScriptSnapshot.fromString(content.get(path)) : undefined,
  };
  const service = ts.createLanguageService(host);
  try {
    const program = service.getProgram();
    const conflicts = program.getSemanticDiagnostics().filter((d) => d.code === 2308)
      .map((d) => ts.flattenDiagnosticMessageText(d.messageText, " "));
    return queries.map(({ path, word, access, line }) => {
      const source = program.getSourceFile(ROOT + path);
      if (!source || !/^[$\w]+$/.test(word)) throw new Error("Invalid query.");
      let position = source.text.lastIndexOf(word);
      if (line !== undefined) {
        const starts = source.getLineStarts();
        if (!Number.isInteger(line) || line < 1 || line > starts.length) {
          throw new Error("Invalid anchor line.");
        }
        const start = starts[line - 1];
        const text = source.text.slice(start, starts[line] ?? source.text.length);
        const match = [...text.matchAll(/[$\w]+/g)].find((token) => token[0] === word);
        position = match ? start + match.index : -1;
      }
      if (position < 0) throw new Error("Query anchor is absent.");
      const candidates = service.getDefinitionAtPosition(source.fileName, position) ?? [];
      const declarations = [];
      const definitions = [];
      const implementations = new Map();
      for (const value of candidates) {
        const target = program.getSourceFile(value.fileName);
        if (!target || !content.has(value.fileName)) continue;
        const { line } = target.getLineAndCharacterOfPosition(value.textSpan.start);
        const role = ["interface", "type", "type parameter"].includes(value.kind) ? "type" : "value";
        const record = { path: target.fileName.slice(ROOT.length), line: line + 1, kind: value.kind, role };
        let at = target;
        for (;;) {
          const child = at.getChildren(target).find((node) =>
            node.getStart(target) <= value.textSpan.start &&
            value.textSpan.start < node.getEnd());
          if (!child) break;
          at = child;
        }
        let alias = false;
        for (let node = at; node && !ts.isSourceFile(node); node = node.parent) {
          if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node) ||
              ts.isImportEqualsDeclaration(node)) alias = true;
        }
        (alias ? declarations : definitions).push(record);
        if (!alias) {
          const symbol = program.getTypeChecker().getSymbolAtLocation(at);
          for (const declaration of symbol?.declarations ?? []) {
            if (!(ts.isFunctionDeclaration(declaration) || ts.isMethodDeclaration(declaration)) ||
                !declaration.body || !declaration.name) continue;
            const file = declaration.getSourceFile();
            if (!content.has(file.fileName)) continue;
            const start = file.getLineAndCharacterOfPosition(declaration.name.getStart(file));
            const end = file.getLineAndCharacterOfPosition(declaration.body.getEnd() - 1);
            implementations.set(file.fileName + ":" + start.line, {
              path: file.fileName.slice(ROOT.length), line: start.line + 1, endLine: end.line + 1,
            });
          }
        }
      }
      const ambiguous = conflicts.some((message) => message.includes("'" + word + "'")) ||
        new Set(definitions.map((d) => d.path)).size > 1;
      const references = access === "references" ? (service.getReferencesAtPosition(source.fileName, position) ?? [])
        .filter((item) => content.has(item.fileName))
        .map((item) => ({
          path: item.fileName.slice(ROOT.length),
          line: program.getSourceFile(item.fileName).getLineAndCharacterOfPosition(item.textSpan.start).line + 1,
        })) : [];
      return {
        status: ambiguous ? "ambiguous" : definitions.length ? "static_definition" : "unresolved",
        definitions: ambiguous ? [] : definitions, declarations, references,
        implementations: ambiguous ? [] : [...implementations.values()],
        provenance: "typescript_static_semantics",
      };
    });
  } finally {
    service.dispose();
  }
}

if (require.main === module) {
  let input = "";
  process.stdin.setEncoding("utf8");
  process.stdin.on("data", (chunk) => {
    input += chunk;
    if (Buffer.byteLength(input, "utf8") > 1024 * 1024) process.exit(2);
  });
  process.stdin.on("end", () => {
    const request = JSON.parse(input);
    const start = performance.now();
    const caseMilliseconds = [];
    const results = request.map((sample) => {
      const caseStart = performance.now();
      const result = analyze(sample);
      caseMilliseconds.push(performance.now() - caseStart);
      return result;
    });
    process.stdout.write(JSON.stringify({
      version: ts.version, ms: performance.now() - start,
      caseMilliseconds, maxRssKiB: process.resourceUsage().maxRSS, results,
    }));
  });
}
