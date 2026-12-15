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

function install() {
  const input = fs.readFileSync(0);
  let offset = input.indexOf(10) + 1;
  const { package: manifest, lock, selected, sources, cpu } =
    JSON.parse(input.subarray(0, offset).toString());
  if (process.arch !== cpu || process.platform !== "linux") throw Error();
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
}

function pages() {
  let count = 0, entries = 0, bytes = 0;
  // Only count regular static output. Do not copy any generated file to the host.
  function visit(directory, depth) {
    if (depth > 16 || !fs.lstatSync(directory).isDirectory()) throw Error();
    for (const name of fs.readdirSync(directory)) {
      if (++entries > 1024) throw Error();
      const file = directory + "/" + name;
      const stat = fs.lstatSync(file);
      if (stat.isDirectory()) visit(file, depth + 1);
      else {
        bytes += stat.size;
        if (!stat.isFile() || stat.nlink !== 1 || bytes > 8388608) throw Error();
        if (name.endsWith(".html") && stat.size && ++count > 512) throw Error();
      }
    }
  }
  try {
    visit(site + "/dist", 0);
    const index = fs.lstatSync(site + "/dist/index.html");
    return index.isFile() && index.size ? count : 0;
  } catch { return 0; }
}

install();
const result = spawnSync(process.execPath, [tools + "/node_modules/astro/bin/astro.mjs", "build"], {
  cwd: site, env: { ...env, NODE_ENV: "production" }, timeout: 75000, killSignal: "SIGKILL",
  maxBuffer: 262144,
});
if (result.error || result.signal || ![0,1].includes(result.status)) throw Error();
const count = result.status === 0 && pages();
process.stdout.write(count ? "passed " + count + "\n" : "failed\n");
