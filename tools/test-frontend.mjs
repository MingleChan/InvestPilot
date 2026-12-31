import * as esbuild from "esbuild";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
const tmp = await fs.mkdtemp(path.join(os.tmpdir(), "investpilot-tests-"));
try {
  const p = path.join(tmp, "tests.cjs");
  await esbuild.build({
    entryPoints: ["tests/frontend/domain.test.ts"],
    outfile: p,
    platform: "node",
    format: "cjs",
    bundle: true,
  });
  const run = spawnSync(process.execPath, ["--test", p, "tests/frontend/protect-dist.test.mjs"], { stdio: "inherit" });
  process.exitCode = run.status ?? 1;
} finally {
  await fs.rm(tmp, { recursive: true, force: true });
}
