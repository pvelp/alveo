"use strict";

// Only the pinned container bootstrap invokes this program. No project modules
// run in this process, and no diagnostic text is part of the result protocol.
const fs = require("node:fs");
const path = require("node:path");
const { run } = require("node:test");
const site = "/tmp/site";
const script = /\.[cm]?[jt]s$/;
const suite = /\.test\.[cm]?[jt]s$/;

function materialize(files) {
  fs.mkdirSync(site);
  fs.writeFileSync(site + "/package.json", '{"type":"module"}', { flag: "wx" });
  for (const [name, source] of files) {
    const target = path.resolve(site, name);
    if (target !== site + "/" + name || name.includes("\\") ||
        name.split("/").includes("node_modules") ||
        !(script.test(name) || /\.(css|html)$/.test(name))) throw Error();
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, source, { flag: "wx" });
  }
}

function typecheck(files) {
  const ts = require("typescript");
  const names = [...files.keys()].filter(name => script.test(name));
  const typed = names.some(name => name.endsWith("ts"));
  const options = {
    strict: true, noEmit: true, allowJs: true, allowImportingTsExtensions: true,
    erasableSyntaxOnly: true, verbatimModuleSyntax: true,
    target: ts.ScriptTarget.ESNext, module: ts.ModuleKind.NodeNext,
    noLib: !typed, noResolve: !typed, types: typed ? ["node"] : [],
  };
  const host = ts.createCompilerHost(options);
  // Triple-slash references and module specifiers also go through the compiler host.
  const allowed = name => {
    const resolved = path.resolve(name);
    return resolved.startsWith(site + "/") ||
      /^\/tmp\/node_modules\/(?:typescript\/lib|@types\/node|undici-types)\//.test(resolved);
  };
  host.fileExists = name => allowed(name) && ts.sys.fileExists(name);
  host.readFile = name => allowed(name) ? ts.sys.readFile(name) : undefined;
  const program = ts.createProgram(names.map(name => site + "/" + name), options, host);
  if (program.getSyntacticDiagnostics().length) return false;
  if (!typed) return true;
  for (const name of names) {
    if (!name.endsWith("ts")) continue;
    const source = program.getSourceFile(site + "/" + name);
    if (!source || source.checkJsDirective?.enabled === false) return false;
  }
  if (program.getOptionsDiagnostics().length || program.getGlobalDiagnostics().length) throw Error();
  return !program.getSemanticDiagnostics().length;
}

// Resolve against the snapshot, never the container filesystem or tool cache.
function local(from, reference) {
  let name;
  try {
    name = decodeURIComponent(reference.trim().split(/[?#]/, 1)[0]);
  } catch {
    return null;
  }
  if (!name || name.includes(":") || name.includes("\\") || name.startsWith("//")) return null;
  return name.startsWith("/") ? path.normalize(name.slice(1)) : path.join(path.dirname(from), name);
}

function entriesForPage(files, entries, name, source) {
  let valid = true;
  const document = require("parse5").parse(source, {
    onParseError: error => { if (error.code !== "missing-doctype") valid = false; },
  });
  const pending = [document];
  while (pending.length) {
    const element = pending.pop();
    pending.push(...(element.childNodes || []));
    if (element.content) pending.push(element.content);
    const tag = element.tagName;
    if (!tag) continue;
    const attrs = Object.fromEntries(element.attrs.map(a => [a.name, a.value]));
    if (tag === "base" || attrs.srcset !== undefined || attrs.srcdoc !== undefined) return false;
    const stylesheet = tag === "link" && /\bstylesheet\b/i.test(attrs.rel);
    if (stylesheet && !attrs.href) return false;
    for (const key of ["href", "src", "poster", "action", "formaction", "data"]) {
      const value = attrs[key];
      if (value === undefined || (key === "data" && tag !== "object")) continue;
      if (tag === "a" && key === "href" && value.startsWith("#")) continue;
      const target = local(name, value);
      if (!files.has(target) || (stylesheet && !target.endsWith(".css"))) return false;
      if (tag === "script") {
        if (!script.test(target)) return false;
        entries.add(target);
      }
    }
    if (tag === "style" || (tag === "script" && !attrs.src)) {
      const text = element.childNodes.map(n => n.value).join("");
      if (!text.trim()) continue;
      const entry = name + ":" + entries.size + (tag === "style" ? ".css" : ".js");
      entries.add(entry);
      files.set(entry, text);
    }
  }
  return valid;
}

async function browserBuild(files) {
  const entries = new Set([...files.keys()].filter(name => name.endsWith(".css")));
  for (const [name, source] of files) {
    if (name.endsWith(".html") && !entriesForPage(files, entries, name, source)) return false;
  }
  if (!entries.size) return true;
  // The pinned WASM wrapper launches node by basename.
  process.env.PATH = path.dirname(process.execPath);
  const esbuild = require("esbuild-wasm");
  const snapshot = {
    name: "snapshot",
    setup(build) {
      build.onResolve({ filter: /.*/ }, args => {
        if (args.kind === "entry-point") return { path: args.path, namespace: "site" };
        const target = local(args.importer, args.path);
        const bare = script.test(args.importer) && !/^(?:\.\.?\/|\/)/.test(args.path);
        if (bare || !files.has(target) || target.endsWith(".html")) {
          return { errors: [{ text: "Unresolved site reference" }] };
        }
        return { path: target, namespace: "site" };
      });
      build.onLoad({ filter: /.*/, namespace: "site" }, ({ path }) => ({
        contents: files.get(path),
        loader: path.endsWith(".css") ? "css" : path.endsWith("ts") ? "ts" : "js",
      }));
    },
  };
  try {
    const result = await esbuild.build({
      entryPoints: [...entries].map((input, i) => ({ in: input, out: String(i) })),
      platform: "browser", format: "esm", bundle: true, write: false,
      outdir: "/tmp/out", logLevel: "silent", plugins: [snapshot],
    });
    return result.warnings.length === 0;
  } catch (error) {
    if (error.errors?.length) return false;
    throw error;
  } finally {
    await esbuild.stop();
  }
}

async function checkSuites(files) {
  // Node also counts empty files as passing pseudo-tests. Require a real summary
  // from every file, then reconcile those counts with the parent summary.
  const pending = new Set(files);
  let total = 0;
  let ok = true;
  let final;
  const stream = run({
    cwd: site, files, concurrency: 1, isolation: "process",
    execArgv: ["--permission", "--allow-fs-read=" + site],
  });
  for await (const { type, data } of stream) {
    if (type === "test:fail" && data.details.error.signal) throw Error();
    if (type === "test:fail" || data.skip || data.todo) ok = false;
    if (type !== "test:summary") continue;
    const { counts, file, success } = data;
    if (!success || !counts.tests || counts.passed !== counts.tests ||
        counts.cancelled || counts.failed || counts.skipped || counts.todo) ok = false;
    if (final) throw Error();
    if (file === undefined) {
      final = counts;
    } else {
      if (!pending.delete(file)) throw Error();
      total += counts.tests;
    }
  }
  if (!final) throw Error();
  return [ok && !pending.size && total === final.tests, total];
}

async function main() {
  if (process.cwd() !== "/tmp" || process.execPath !== "/usr/local/bin/node") throw Error();
  const files = new Map(Object.entries(JSON.parse(fs.readFileSync(0, "utf8"))));
  const suites = [...files.keys()].filter(name => suite.test(name)).map(name => site + "/" + name);
  if (!suites.length) throw Error();
  materialize(files);
  if (!typecheck(files) || !await browserBuild(files)) return [false, 0];
  return checkSuites(suites);
}

main().then(([ok, count]) => {
  fs.writeSync(1, (ok ? "passed " : "failed ") + count + "\n");
}).catch(() => { process.exitCode = 1; });
