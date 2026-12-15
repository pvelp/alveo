"use strict";

// Only the offline tool bootstrap runs this program. The Next child may
// execute project modules. Its console and its output tree are untrusted.
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const site = "/tmp/site";

function materialize(files) {
  fs.mkdirSync(site);
  fs.writeFileSync(site + "/package.json", '{"private":true}', { flag: "wx" });
  for (const [name, source] of Object.entries(files)) {
    const target = path.resolve(site, name);
    if (target !== site + "/" + name || name.includes("\\") ||
        name.split("/").some(part => part.startsWith(".") || part === "node_modules") ||
        /^(out|public)\//.test(name) || /(^|[/.])config\./.test(name) ||
        !/\.(?:[cm]?js|jsx|tsx?|css)$/.test(name)) throw Error();
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, source, { flag: "wx" });
  }
}

function reactTypes(names) {
  const ts = require("typescript");
  const declarations = site + "/.styles.d.ts";
  fs.writeFileSync(declarations,
    'declare module "*.module.css" { const styles: Record<string, string>; export default styles; }',
    { flag: "wx" });
  const scripts = names.filter(name => !name.endsWith(".css"));
  const program = ts.createProgram([...scripts.map(name => site + "/" + name), declarations], {
    strict: true, noEmit: true, allowJs: true, allowImportingTsExtensions: true,
    skipLibCheck: true, types: ["react", "react-dom"], jsx: ts.JsxEmit.ReactJSX,
    target: ts.ScriptTarget.ESNext, module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
  });
  if (program.getOptionsDiagnostics().length || program.getGlobalDiagnostics().length) throw Error();
  return !program.getSyntacticDiagnostics().length && !program.getSemanticDiagnostics().length;
}

async function reactBuild(names, typed) {
  const entries = names.filter(name => /^(src\/)?main\.[jt]sx?$/.test(name));
  if (entries.length !== 1 || (typed && !reactTypes(names))) return false;
  process.env.PATH = path.dirname(process.execPath);
  const esbuild = require("esbuild-wasm");
  const sources = new Set(names.map(name => site + "/" + name));
  const snapshot = {
    name: "snapshot",
    setup(build) {
      build.onLoad({ filter: /.*/ }, args => {
        if (!sources.has(args.path) &&
            !/^\/tmp\/node_modules\/(react|react-dom|scheduler)\//.test(args.path)) {
          return { errors: [{ text: "Unknown source" }] };
        }
      });
    },
  };
  try {
    const result = await esbuild.build({
      absWorkingDir: site, entryPoints: entries, outfile: "out/main.js",
      bundle: true, minify: true, platform: "browser", format: "esm",
      jsx: "automatic", loader: { ".js": "jsx" }, plugins: [snapshot],
      define: { "process.env.NODE_ENV": '"production"' }, logLevel: "silent",
    });
    if (result.warnings.length) return false;
    const css = fs.existsSync(site + "/out/main.css") ? '<link rel="stylesheet" href="/main.css">' : "";
    fs.writeFileSync(site + "/out/index.html",
      '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">' +
      css + '<div id="root"></div><script type="module" src="/main.js"></script>', { flag: "wx" });
    return true;
  } catch (error) {
    if (error.errors?.length) return false;
    throw error;
  } finally {
    await esbuild.stop();
  }
}

function nextBuild(typed) {
  const config = {
    output: "export", trailingSlash: true, images: { unoptimized: true },
    experimental: { cpus: 1 },
  };
  fs.writeFileSync(site + "/next.config.js", "module.exports = " + JSON.stringify(config),
    { flag: "wx" });
  if (typed) {
    // Next runs its own TS checks, including generated route constraints.
    fs.writeFileSync(site + "/tsconfig.json", JSON.stringify({
      compilerOptions: {
        strict: true, noEmit: true, allowJs: true, skipLibCheck: true, jsx: "react-jsx",
        target: "ESNext", module: "ESNext", moduleResolution: "bundler", incremental: false,
      },
      include: ["next-env.d.ts", "**/*.ts", "**/*.tsx", ".next/types/**/*.ts"],
    }), { flag: "wx" });
  }
  const result = spawnSync(process.execPath, [require.resolve("next/dist/bin/next"), "build", "--webpack"], {
    cwd: site, timeout: 90000, killSignal: "SIGKILL", maxBuffer: 256 * 1024,
    // The bootstrap passed only the fixed offline tool environment.
    env: { ...process.env, CI: "1", NODE_ENV: "production", RAYON_NUM_THREADS: "1" },
  });
  if (result.error || result.signal || ![0, 1].includes(result.status)) throw Error();
  return result.status === 0;
}

function exportSite() {
  const assets = Object.create(null);
  const { O_DIRECTORY, O_NOFOLLOW, O_NONBLOCK } = fs.constants;
  let remaining = 8 * 1024 * 1024;
  let count = 0;
  let entries = 0;
  // Resolve each component relative to a pinned directory descriptor. A
  // leftover build process cannot redirect a later read through a symlink.
  function visit(parent, name, prefix, depth) {
    const fd = fs.openSync(parent + "/" + name, O_NOFOLLOW | O_NONBLOCK);
    try {
      const stat = fs.fstatSync(fd);
      if (stat.isDirectory()) {
        const directory = "/proc/self/fd/" + fd;
        const children = fs.opendirSync(directory);
        try {
          for (let child; (child = children.readSync());) {
            if (++entries > 8192 || depth >= 16 || prefix.length + child.name.length > 256 ||
                !/^[a-zA-Z0-9_@~-][a-zA-Z0-9_@~.-]*$/.test(child.name)) return false;
            if (!visit(directory, child.name, prefix + child.name + "/", depth + 1)) return false;
          }
        } finally {
          children.closeSync();
        }
        return true;
      }
      if (!stat.isFile() || stat.nlink !== 1 || !depth) return false;
      if (name.endsWith(".map")) return true;
      if (!/\.(html|css|js|json|txt)$/.test(name) || ++count > 512 || stat.size > remaining) return false;
      remaining -= stat.size;
      const data = Buffer.alloc(stat.size);
      if (fs.readSync(fd, data) !== data.length || fs.fstatSync(fd).size !== data.length) return false;
      assets[prefix.slice(0, -1)] = data.toString("base64");
      return true;
    } finally {
      fs.closeSync(fd);
    }
  }
  try {
    const root = fs.openSync(site, O_DIRECTORY | O_NOFOLLOW);
    try {
      if (visit("/proc/self/fd/" + root, "out", "", 0) && assets["index.html"]) return assets;
    } finally {
      fs.closeSync(root);
    }
  } catch (error) {
    if (!["ELOOP", "ENOTDIR", "ENOENT", "EACCES", "ENXIO"].includes(error.code)) throw error;
  }
  return null;
}

async function main() {
  if (process.cwd() !== "/tmp" || process.execPath !== "/usr/local/bin/node") throw Error();
  const { profile, files } = JSON.parse(fs.readFileSync(0, "utf8"));
  if (!["react", "next"].includes(profile)) throw Error();
  const names = Object.keys(files);
  const typed = names.filter(name => /\.tsx?$/.test(name));
  if (typed.some(name => /@ts-nocheck\b/i.test(files[name]))) return null;
  materialize(files);
  const built = profile === "react" ? await reactBuild(names, typed.length) : nextBuild(typed.length);
  return built && exportSite();
}

main().then(assets => {
  process.stdout.write(assets ? JSON.stringify(assets) : "failed");
}).catch(() => { process.exitCode = 1; });
