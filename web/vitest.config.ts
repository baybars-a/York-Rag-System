import { randomUUID } from "node:crypto";
import { defineConfig } from "vitest/config";
import tsconfigPaths from "vite-tsconfig-paths";

export default defineConfig({
  plugins: [tsconfigPaths()],
  test: {
    environment: "node",
    // DB-backed tests run against a throwaway SQLite file, never dev.db.
    env: {
      DATABASE_URL: "file:./test-" + randomUUID() + ".db",
      NODE_ENV: "test",
    },
    globalSetup: ["./itest/vitest.globalSetup.ts"],
    include: ["__tests__/**/*.test.ts"],
    hookTimeout: 30_000,
  },
});
