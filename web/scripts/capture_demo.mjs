/**
 * Capture the README demo assets against a REAL running stack.
 *
 * Everything here is a recording of the actual product answering actual
 * queries — the retrieval, the citations and the refusal are all genuine. There
 * is deliberately no stubbing: a screenshot of a mocked answer would misrepresent
 * what the system does, which is the one thing a demo must not do.
 *
 * Prerequisites (see scripts/run_demo.sh, which wires them up):
 *   - Ollama running with the configured model pulled
 *   - the FastAPI RAG service on :8000 with a built index
 *   - the Next.js app on :3000
 *
 * Usage:
 *   node scripts/capture_demo.mjs [--base http://localhost:3000] [--no-video]
 */
import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { argv } from "node:process";

const arg = (name, fallback) => {
  const i = argv.indexOf(name);
  return i !== -1 && argv[i + 1] ? argv[i + 1] : fallback;
};

const BASE = arg("--base", "http://localhost:3000");
const OUT = arg("--out", "docs/img");
const WITH_VIDEO = !argv.includes("--no-video");

// Generation on CPU is slow; the whole point of the capture is to wait for a
// real answer rather than fake one.
const ANSWER_TIMEOUT_MS = 15 * 60 * 1000;

const ANSWERABLE = "Can I get extra time on exams if I have a documented disability?";
const OUT_OF_SCOPE = "What is the best pizza place near campus?";

const VIDEO_DIR = arg("--video-dir", "../.demo-video");

mkdirSync(OUT, { recursive: true });
if (WITH_VIDEO) mkdirSync(VIDEO_DIR, { recursive: true });

/**
 * Wait until the assistant has finished streaming.
 *
 * MessageAssistant renders `.prose-answer` with `stream-caret` while tokens are
 * still arriving and drops the class when the stream ends, so "an answer element
 * exists without the caret" is an exact completion signal — no polling on text
 * length, no guessing.
 */
async function waitForAnswer(page, expected) {
  await page.waitForFunction(
    (n) => document.querySelectorAll(".prose-answer:not(.stream-caret)").length >= n,
    expected,
    { timeout: ANSWER_TIMEOUT_MS, polling: 1000 },
  );
}

async function ask(page, question) {
  const box = page.getByPlaceholder(/ask/i).first();
  await box.click();
  await box.fill(question);
  await box.press("Enter");
}

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1280, height: 900 },
  deviceScaleFactor: 2, // crisp on high-DPI displays
  recordVideo: WITH_VIDEO ? { dir: VIDEO_DIR, size: { width: 1280, height: 900 } } : undefined,
});
const page = await context.newPage();

try {
  console.log(`→ ${BASE}`);
  await page.goto(BASE, { waitUntil: "networkidle", timeout: 60_000 });
  await page.waitForTimeout(1200);

  console.log("→ 1/3 empty state");
  await page.screenshot({ path: `${OUT}/demo_empty_state.png` });

  console.log(`→ 2/3 answering (real generation, may take minutes): "${ANSWERABLE}"`);
  await ask(page, ANSWERABLE);
  // The 3-stage retrieval status is only on screen briefly — grab it early.
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${OUT}/demo_retrieving.png` });
  await waitForAnswer(page, 1);
  await page.waitForTimeout(1500);
  // Scroll back to the question before capturing: the view auto-follows the
  // stream, so a shot taken as-is starts mid-answer with the question hidden
  // behind the sticky header — useless as a hero image.
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.waitForTimeout(600);
  await page.screenshot({ path: `${OUT}/demo_answer.png` });
  // Citations render inline under the answer, so one full-page shot has both.
  await page.screenshot({ path: `${OUT}/demo_answer_full.png`, fullPage: true });

  console.log(`→ 3/3 refusal: "${OUT_OF_SCOPE}"`);
  await ask(page, OUT_OF_SCOPE);
  await waitForAnswer(page, 2);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${OUT}/demo_refusal.png`, fullPage: true });

  console.log("captured");
} finally {
  await context.close();
  await browser.close();
}
