// Compatibility for npm start; the product CLI remains the only server implementation.
import { existsSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { resolve } from "node:path";

const windows = process.platform === "win32";
const local = resolve(windows ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const candidates = existsSync(local) ? [[local]] : windows ? [["py", "-3"], ["python"]] : [["python3"]];
for (const [python, ...prefix] of candidates) {
  const result = spawnSync(python, [...prefix, "-m", "investpilot", "serve", "--no-browser", ...process.argv.slice(2)], {stdio:"inherit"});
  if (result.error?.code === "ENOENT") continue;
  if (result.error) console.error(result.error.message);
  process.exit(result.status ?? 1);
}
console.error("Install Python >=3.11.5 (3.12 recommended) to start InvestPilot.");
process.exit(1);
