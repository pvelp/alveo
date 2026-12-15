// Fixed container entry point. Nothing from the input selects tools or commands.
const fs = require("node:fs");
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { archives, files } = JSON.parse(fs.readFileSync(0, "utf8"));
for (const { name, sha512 } of packages) {
  const raw = Buffer.from(archives[name], "base64");
  if (createHash("sha512").update(raw).digest("base64") !== sha512) process.exit(2);
  const target = "/tmp/node_modules/" + name;
  fs.mkdirSync(target, { recursive: true, mode: 0o700 });
  const extracted = spawnSync("/bin/tar", [
    "--extract", "--gzip", "--no-same-owner", "--no-same-permissions",
    "--strip-components=1", "--directory", target, "--file=-"
  ], { input: raw, timeout: 10000 });
  if (extracted.status !== 0 || extracted.stderr.length) process.exit(2);
}
fs.writeFileSync("/tmp/web_runner.cjs", runner, { flag: "wx", mode: 0o600 });
const result = spawnSync(process.execPath, ["/tmp/web_runner.cjs"], {
  input: JSON.stringify(files), timeout: 48000, maxBuffer: 65536,
  env: { HOME: "/tmp", PATH: "/usr/local/bin:/usr/bin:/bin" }
});
if (result.status !== 0 || result.stderr.length) process.exit(2);
process.stdout.write(result.stdout);
