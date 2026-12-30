import "dotenv/config";
import { openSync, closeSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { execFileSync } from "node:child_process";

const url = process.env.DATABASE_URL;
if (!url || !url.startsWith("file:") || url.length === 5 || url.includes("?")) {
  throw Error("Set DATABASE_URL to a local SQLite file path");
}
const file = resolve(url.slice(5));
mkdirSync(dirname(file), { recursive: true });
closeSync(openSync(file, "a"));
execFileSync(
  process.execPath,
  ["node_modules/prisma/build/index.js", "migrate", "deploy"],
  { stdio: "inherit" },
);
