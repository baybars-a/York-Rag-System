import { execFileSync } from "node:child_process";
import { rmSync } from "node:fs";
import type { TestProject } from "vitest/node";

export default function setup(project: TestProject) {
  const url = project.config.env.DATABASE_URL;
  if (!url || !/^file:\.\/test-[0-9a-f-]+\.db$/.test(url))
    throw Error("Disposable test database required");
  execFileSync(process.execPath, ["scripts/database.mjs"], {
    env: { ...process.env, DATABASE_URL: url },
    stdio: "inherit",
  });
  process.once("exit", () => {
    for (const suffix of ["", "-journal", "-wal", "-shm"])
      rmSync(url.slice(5) + suffix, { force: true });
  });
}
