import { execSync } from "node:child_process";
import { rmSync } from "node:fs";

// Create a fresh schema in the throwaway test DB, then delete it on teardown.
export default function setup() {
  const env = { ...process.env, DATABASE_URL: "file:./test.db" };
  // Start clean, then create the schema in the throwaway DB.
  for (const f of ["test.db", "test.db-journal"]) {
    try {
      rmSync(f);
    } catch {}
  }
  execSync("npx prisma db push", { env, stdio: "ignore" });

  return () => {
    for (const f of ["test.db", "test.db-journal"]) {
      try {
        rmSync(f);
      } catch {}
    }
  };
}
