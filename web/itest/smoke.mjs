/** Built browser smoke with a controlled upstream. No model or network required. */
import { chromium } from "playwright";
import { randomUUID } from "node:crypto";
import { spawn, execFileSync } from "node:child_process";
import { createServer } from "node:http";
import { once } from "node:events";
import { setTimeout as sleep } from "node:timers/promises";
import { rmSync } from "node:fs";
import assert from "node:assert/strict";
import Database from "better-sqlite3";

const base = "http://127.0.0.1:19763";
const file = "test-" + randomUUID() + ".db";
const env = {
  ...process.env,
  AUTH_URL: base,
  AUTH_SECRET: randomUUID(),
  DATABASE_URL: "file:./" + file,
  API_SHARED_SECRET: randomUUID(),
  RAG_API_URL: "http://127.0.0.1:19764",
};
const frame = (e, d) => "event: " + e + "\ndata: " + JSON.stringify(d) + "\n\n";
const message =
  "I could not find sufficient evidence in the university policy corpus to answer confidently.";
const no = {
  status: "refused",
  refused: true,
  reason: "model",
  answer: message,
  sources: [],
  confidence: 0,
};
const long = "section_".repeat(36) + ".pdf";
const source = {
  text_preview: long,
  chunk_id: "abc",
  snapshot: "sample",
  section_id: "",
  file_name: long,
  page_number: 7,
  score: 0.8,
};
const yes = {
  ...no,
  status: "answer",
  reason: "extract",
  answer: "[1] " + long,
  refused: false,
  sources: [source],
};
let mode = "eof",
  closed = 0;
const api = createServer((req, res) => {
  assert.equal(req.headers["x-api-key"], env.API_SHARED_SECRET);
  const test = mode;
  req.resume();
  res.writeHead(200, { "Content-Type": "text/event-stream" });
  res.write(frame("status", { stage: "searching" }));
  if (test !== "early") res.write(frame("token", { text: "UNVALIDATED" }));
  if (test === "late" || test === "early") res.on("close", () => closed++);
  else if (test === "eof") res.end();
  else if (test === "reset") setTimeout(() => res.destroy(), 80);
  else
    setTimeout(
      () =>
        res.end(frame("done", test === "long" ? yes : no) + frame("done", yes)),
      240,
    );
});
let next, browser, db;
try {
  await new Promise((resolve, reject) =>
    api.once("error", reject).listen(19764, "127.0.0.1", resolve),
  );
  for (let i = 0; i < 2; i++)
    execFileSync(process.execPath, ["scripts/database.mjs"], {
      env,
      stdio: "inherit",
    });
  db = new Database(file, { fileMustExist: true });
  next = spawn(
    process.execPath,
    [
      "node_modules/next/dist/bin/next",
      "start",
      "-H",
      "127.0.0.1",
      "-p",
      "19763",
    ],
    { env, stdio: "inherit" },
  );
  for (let i = 0; i < 60; i++) {
    if (next.exitCode !== null) throw Error("Next failed");
    if (
      await fetch(base)
        .then((r) => r.ok)
        .catch(() => false)
    )
      break;
    await sleep(500);
  }
  browser = await chromium.launch({ headless: true });
  const p = await browser.newPage();
  p.setDefaultTimeout(12000);
  await p.route("**/*", (r) =>
    new URL(r.request().url()).origin === base ? r.continue() : r.abort(),
  );
  const btn = (name) => p.getByRole("button", { name, exact: true });
  const result = p.locator(".prose-answer");
  const ask = async (which, title = which) => {
    mode = which;
    await p.locator("textarea").fill(title);
    await btn("Send").click();
  };
  const reset = async () => {
    await btn("New question").click();
    await result.first().waitFor({ state: "detached" });
  };
  await p.goto(base);
  await p.getByRole("link", { name: "Sign in" }).waitFor();
  for (const which of ["early", "late", "eof", "reset"]) {
    await ask(which);
    if (which === "early" || which === "late") {
      await sleep(380);
      await btn("Stop generating").click();
      await p.getByText(/Stopped\. No answer/).waitFor();
    } else await p.getByText(/interrupted/).waitFor();
    assert.equal(await result.count(), 0);
    assert.doesNotMatch(
      await p.locator("body").innerText(),
      /UNVALIDATED|Searching policies/,
    );
    await reset();
  }
  assert.equal(closed, 2);
  for (const width of [360, 390, 1280]) {
    await p.setViewportSize({ width, height: 860 });
    await ask("long");
    await btn("Stop generating").waitFor();
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
    await p.getByText("Read passage", { exact: true }).click();
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
    assert.equal(await p.locator("blockquote").textContent(), long);
    await reset();
  }
  await p.goto(base + "/signin");
  const email = randomUUID() + "@example.invalid",
    password = randomUUID() + "!A9";
  const fill = async () => {
    await p.locator("input[name=email]").fill(email);
    await p.locator("input[name=password]").fill(password);
    await p.locator("button[type=submit]").click();
  };
  await btn("Sign up").click();
  await fill();
  await btn("Continue to sign in").click();
  await fill();
  await btn("History").waitFor();
  db.exec(
    "CREATE TRIGGER fail BEFORE INSERT ON Message BEGIN SELECT RAISE(ABORT,'synthetic failure'); END;",
  );
  await ask("failure");
  await p.getByText(/Could not save/).waitFor();
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM Conversation").get().n, 0);
  db.exec("DROP TRIGGER fail");
  await reset();
  await ask("refuse", "First");
  await result.waitFor();
  assert.equal(await result.textContent(), message);
  await reset();
  await ask("long", "Second");
  await result.waitFor();
  await btn("History").click();
  await btn("First").waitFor();
  await btn("Close history").click();
  await p.route("**/api/conversations", (r) => r.fulfill({ status: 500 }), {
    times: 1,
  });
  await btn("History").click();
  await p.getByText(/Could not refresh/).waitFor();
  await p.route(
    "**/api/conversations/*",
    async (r) => {
      await sleep(900);
      await r.continue().catch(() => {});
    },
    { times: 1 },
  );
  await btn("First").click();
  await btn("History").click();
  await btn("Second").click();
  await sleep(1200);
  assert.equal(await result.textContent(), yes.answer);
  await btn("History").click();
  await btn("First").click();
  await p.getByText(message, { exact: true }).waitFor();
  assert.equal(await result.count(), 1);
  await p.context().clearCookies();
  await ask("expired");
  await p.getByText(/Session expired/).waitFor();
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM Message").get().n, 4);
  console.log(
    "PASS built smoke. EOF, reset, both stops, duplicate terminal, widths, atomic failure, history, session.",
  );
} finally {
  await browser?.close();
  db?.close();
  if (next && next.exitCode === null) {
    next.kill();
    await once(next, "exit");
  }
  api.closeAllConnections();
  api.close();
  for (const suffix of ["", "-wal", "-shm", "-journal"])
    rmSync(file + suffix, { force: true });
}
