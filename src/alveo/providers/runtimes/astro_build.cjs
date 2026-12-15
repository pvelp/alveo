"use strict";

// Pinned Node image only. Keep the npm cache and the entire native tool installation ephemeral.
const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { spawnSync } = require("node:child_process");
const tools = "/opt/alveo";
const site = "/tmp/site";
const env = {
  HOME: "/tmp", PATH: "/usr/local/bin:/usr/bin:/bin", CI: "1",
  ASTRO_TELEMETRY_DISABLED: "1", npm_config_offline: "true",
  npm_config_ignore_scripts: "true", npm_config_update_notifier: "false",
  RAYON_NUM_THREADS: "1",
};

function write(file, data) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, data, { flag: "wx", mode: 0o600 });
}

function preload(collection, parser) {
  if (!parserPins.length && collection === undefined && parser === undefined) return null;
  if (parserPins.length !== 2 || !["populated", "empty"].includes(collection.variant)) throw Error();
  const modules = "/tmp/parser/node_modules/";
  for (const { name, sha512 } of parserPins) {
    const raw = Buffer.from(parser[name], "base64");
    if (createHash("sha512").update(raw).digest("base64") !== sha512) throw Error();
    const target = modules + name;
    fs.mkdirSync(target, { recursive: true, mode: 0o700 });
    const result = spawnSync("/bin/tar", [
      "--extract", "--gzip", "--no-same-owner", "--no-same-permissions",
      "--strip-components=1", "--directory", target, "--file=-"
    ], { input: raw, timeout: 10000 });
    if (result.status !== 0 || result.error || result.stderr.length) throw Error();
  }
  // Resolve the complete parser before npm or the compiler can run.
  const { parse } = require(modules + "parse5");
  const { decodeHTML } = require(modules + "entities");
  for (const name of collection.directories) {
    if ((name !== "src/content" && !name.startsWith("src/content/")) ||
        path.resolve(site, name) !== site + "/" + name ||
        name.split("/").includes("node_modules")) throw Error();
    fs.mkdirSync(site + "/" + name, { recursive: true, mode: 0o700 });
  }
  return { collection, parse, decodeHTML };
}

function install() {
  const input = fs.readFileSync(0);
  let offset = input.indexOf(10) + 1;
  const { package: manifest, lock, selected, sources, cpu, collection, parser } =
    JSON.parse(input.subarray(0, offset).toString());
  if (process.arch !== cpu || process.platform !== "linux") throw Error();
  const check = preload(collection, parser);
  for (const key of selected) {
    const length = input.readUInt32BE(offset);
    offset += 4;
    const bytes = input.subarray(offset, offset + length);
    offset += length;
    const hash = createHash("sha512").update(bytes).digest();
    if (hash.length !== 64 || "sha512-" + hash.toString("base64") !== lock.packages[key].integrity)
      throw Error();
    const hex = hash.toString("hex");
    const file = path.join("/tmp/cache/_cacache/content-v2/sha512",
      hex.slice(0,2), hex.slice(2,4), hex.slice(4));
    if (!fs.existsSync(file)) write(file, bytes);
  }
  if (offset !== input.length) throw Error();
  write(tools + "/package.json", JSON.stringify(manifest));
  write(tools + "/package-lock.json", JSON.stringify(lock));
  const result = spawnSync(process.execPath, [
    "/usr/local/lib/node_modules/npm/bin/npm-cli.js", "ci", "--offline", "--ignore-scripts",
    "--no-bin-links", "--no-audit", "--no-fund", "--cache=/tmp/cache",
  ], { cwd: tools, env, timeout: 60000, killSignal: "SIGKILL", maxBuffer: 262144 });
  if (result.status !== 0 || result.error) throw Error();
  // npm can silently skip a broken optional package. Check every reviewed Linux dependency.
  for (const key of selected) {
    const installed = JSON.parse(fs.readFileSync(tools + "/" + key + "/package.json", "utf8"));
    if (installed.name !== key.split("node_modules/").at(-1) ||
        installed.version !== lock.packages[key].version) throw Error();
  }
  write(site + "/package.json", JSON.stringify(manifest));
  fs.symlinkSync(tools + "/node_modules", site + "/node_modules");
  for (const [name, text] of Object.entries(sources)) {
    if (path.resolve(site, name) !== site + "/" + name || !name.startsWith("src/") ||
        name.split("/").includes("node_modules")) throw Error();
    write(site + "/" + name, text);
  }
  return check;
}

const normalize = text => text.replace(/\s+/gu, " ").trim();
const excluded = new Set(["script", "style", "template", "noscript", "title"]);

function hiddenElement(node) {
  if (excluded.has(node.tagName)) return true;
  const attrs = node.attrs ?? [];
  if ((node.tagName === "dialog" || node.tagName === "details") &&
      !attrs.some(attr => attr.name === "open")) return true;
  return attrs.some(({ name, value }) => {
    if (name === "hidden" || name === "inert") return true;
    if (name === "aria-hidden") return value.trim().toLowerCase() === "true";
    if (name !== "style") return false;
    // Conservative static checks only. External CSS requires a browser.
    const inline = value.toLowerCase().replace(/\/\*[\s\S]*?\*\//g, "").replace(/\s/g, "");
    return inline.split(";").some(rule =>
      /^(?:display:none|visibility:(?:hidden|collapse)|content-visibility:hidden|opacity:0+(?:\.0+)?%?)(?:!important)?$/.test(rule));
  });
}

function inspectPage(check, selected, source) {
  const { collection, parse, decodeHTML } = check;
  const populated = collection.variant === "populated";
  const denied = [collection.draft];
  if (!populated) denied.push(collection.published);
  if (selected && populated) denied.push(collection.empty);
  const document = parse(source, {
    onParseError(error) { if (error.code !== "missing-doctype") throw Error(); },
  });
  // Keep the visibility test separate from the leak check. Even comments,
  // attributes and inert template contents are part of the delivered HTML.
  const visible = [], all = [];
  const stack = [{ node: document, body: false, hidden: false }];
  while (stack.length) {
    const { node, body, hidden } = stack.pop();
    if (node.nodeName === "#text") {
      all.push(node.value);
      if (body && !hidden) visible.push(node.value);
      continue;
    }
    const hide = hidden || hiddenElement(node);
    const children = node.content?.childNodes ?? node.childNodes ?? [];
    for (let i = children.length - 1; i >= 0; i--) {
      stack.push({ node: children[i], body: body || node.tagName === "body", hidden: hide });
    }
  }
  const texts = [source, decodeHTML(source), all.join(""), all.join(" "),
    visible.join(""), visible.join(" ")].map(normalize);
  if (denied.some(marker => texts.some(text => text.includes(normalize(marker))))) throw Error();
  if (selected) {
    const marker = normalize(populated ? collection.published : collection.empty);
    if (!marker || !normalize(visible.join("")).includes(marker)) throw Error();
  }
}

function pages(check) {
  let count = 0, entries = 0, bytes = 0;
  const root = site + "/dist";
  const selected = check && root + check.collection.route + "index.html";
  const absent = new Set();
  for (const route of check?.collection.absent_routes ?? []) {
    const base = root + route.slice(0, -1);
    absent.add(base);
    absent.add(base + ".html");
    absent.add(base + ".htm");
    absent.add(base + "/index.html");
  }
  let found = false;
  // Only count regular static output. Do not copy any generated file to the host.
  function visit(directory, depth) {
    if (depth > 16 || !fs.lstatSync(directory).isDirectory()) throw Error();
    for (const name of fs.readdirSync(directory)) {
      if (++entries > 1024) throw Error();
      const file = directory + "/" + name;
      if (absent.has(file)) throw Error();
      const stat = fs.lstatSync(file);
      if (stat.isDirectory()) visit(file, depth + 1);
      else {
        bytes += stat.size;
        if (!stat.isFile() || stat.nlink !== 1 || bytes > 8388608) throw Error();
        if (name.endsWith(".html") && stat.size && ++count > 512) throw Error();
        if (check && /\.html?$/i.test(name)) {
          const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW |
            fs.constants.O_NONBLOCK);
          try {
            const opened = fs.fstatSync(fd);
            if (opened.ino !== stat.ino || opened.dev !== stat.dev || opened.size !== stat.size)
              throw Error();
            const data = Buffer.alloc(stat.size);
            if (fs.readSync(fd, data) !== data.length || fs.fstatSync(fd).size !== data.length)
              throw Error();
            inspectPage(check, file === selected, new TextDecoder("utf8", { fatal: true }).decode(data));
            if (file === selected) found = true;
          } finally { fs.closeSync(fd); }
        }
      }
    }
  }
  try {
    visit(root, 0);
    if (check && !found) return 0;
    const index = fs.lstatSync(root + "/index.html");
    return index.isFile() && index.size ? count : 0;
  } catch { return 0; }
}

const check = install();
const result = spawnSync(process.execPath, [tools + "/node_modules/astro/bin/astro.mjs", "build"], {
  cwd: site, env: { ...env, NODE_ENV: "production" }, timeout: 75000, killSignal: "SIGKILL",
  maxBuffer: 262144,
});
if (result.error || result.signal || ![0,1].includes(result.status)) throw Error();
const count = result.status === 0 && pages(check);
process.stdout.write(count ? "passed " + count + "\n" : "failed\n");
