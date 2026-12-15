// Fixed container entry. The host frames each verified archive with a big-endian size.
// The final frame is the only input visible to the stage runner.
const fs = require("node:fs");
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const data = fs.readFileSync(0);
let offset = 0;
for (const {name, sha512} of packages) {
  const size = data.readUInt32BE(offset);
  offset += 4;
  const raw = data.subarray(offset, offset + size);
  offset += size;
  if (raw.length !== size || createHash("sha512").update(raw).digest("base64") !== sha512)
    process.exit(2);
  const dest = "/tmp/node_modules/" + name;
  const target = name.startsWith("@next/swc-") ? "/opt/alveo-native" : dest;
  if (target !== dest) {
    fs.mkdirSync("/tmp/node_modules/@next", {recursive:true, mode:0o700});
    fs.symlinkSync(target, dest);
  }
  fs.mkdirSync(target, {recursive:true, mode:0o700});
  const proc = spawnSync("/bin/tar", [
    "--extract", "--gzip", "--no-same-owner", "--no-same-permissions",
    "--strip-components=1", "--directory", target, "--file=-"
  ], {input:raw, timeout:30000});
  if (proc.status !== 0 || proc.stderr.length) process.exit(2);
}
const file = "/tmp/frontend_" + stage + ".cjs";
fs.writeFileSync(file, runner, {flag:"wx", mode:0o600});
const env = { HOME:"/tmp", PATH:"/usr/local/bin:/usr/bin:/bin", NEXT_TELEMETRY_DISABLED:"1",
  NEXT_DISABLE_SWC_WASM:"1", NEXT_DISABLE_SWC_DOWNLOAD:"1", npm_config_offline:"true" };
if (stage === "browser") env.PLAYWRIGHT_BROWSERS_PATH = "/ms-playwright";
const child = spawnSync(process.execPath, [file], {
  input:data.subarray(offset), timeout:100000,
  maxBuffer:stage === "browser" && !capture ? 65536 : 12582912, env
});
if (child.status !== 0 || child.stderr.length) process.exit(2);
process.stdout.write(child.stdout);
