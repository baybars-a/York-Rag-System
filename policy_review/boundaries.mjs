import { strict as assert } from "node:assert";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";

const turns = JSON.parse(readFileSync(process.argv[2], "utf8"));
const origin = process.env.AUTH_URL;
assert.equal(origin, "http://127.0.0.1:19759");
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage();
page.setDefaultTimeout(25000);
// Chromium may evict network bodies for event streams. Observe a clone of the
// actual fetch response, leaving the original stream with the production parser.
await page.addInitScript(() => {
  const fetchOriginal = window.fetch.bind(window);
  window.chatFrames = [];
  window.fetch = async (...args) => {
    const res = await fetchOriginal(...args);
    if (new URL(res.url).pathname === "/api/chat") {
      window.chatFrames.push(res.clone().text());
    }
    return res;
  };
});
await page.route("**/*", (r) =>
  new URL(r.request().url()).origin === origin ? r.continue() : r.abort(),
);
const btn = (name) => page.getByRole("button", {name, exact:true});
const answers = page.locator(".prose-answer");
async function checkAnswer(i) {
  const expected = turns[i];
  const answer = answers.nth(i);
  await answer.waitFor();
  assert.ok((await answer.textContent()) === expected.answer, "Displayed text changed");
  const block = answer.locator("..");
  const label = {answer:"Sources retrieved", refused:"Insufficient evidence",
                 clarify:"More detail needed"}[expected.status];
  assert.ok((await block.innerText()).includes(label), "Badge changed");
  const cards = block.locator("button[aria-expanded]");
  assert.equal(await cards.count(),expected.sources.length);
  for (let j=0;j<expected.sources.length;j++) {
    const source = expected.sources[j];
    const button = cards.nth(j);
    await button.click();
    const card = button.locator("..");
    assert.ok((await card.locator("blockquote").textContent()) === source.text_preview,
              "Passage mismatch");
    const details = await card.textContent();
    for (const field of [source.file_name,source.chunk_id,source.snapshot,
                         source.start+"–"+source.end,source.title || source.file_name]) {
      assert.ok(details.includes(field), "Source identity mismatch");
    }
    if (Number.isInteger(source.page_number)) {
      assert.ok(details.includes("page "+source.page_number));
    }
    if (source.url) assert.equal(await card.locator("a").getAttribute("href"),new URL(source.url).href);
    await button.click();
  }
}
try {
  await page.goto(origin+"/signin");
  const email=randomUUID()+"@example.invalid", password=randomUUID()+"@Z9";
  async function fill() {
    await page.locator("input[name=email]").fill(email);
    await page.locator("input[name=password]").fill(password);
    await page.locator("button[type=submit]").click();
  }
  await btn("Sign up").click();
  await fill();
  await btn("Continue to sign in").click();
  await fill();
  await btn("History").waitFor();
  for (let i=0;i<turns.length;i++) {
    const t=turns[i];
    const response=page.waitForResponse(r=>new URL(r.url()).pathname==="/api/chat");
    await page.locator("textarea").fill(t.query);
    await btn("Send").click();
    assert.equal((await response).status(), 200);
    await page.waitForFunction(n => window.chatFrames.length > n, i);
    const body=await page.evaluate(n=>window.chatFrames[n], i);
    const terminal=body.split("\n\n").filter(s=>s.startsWith("event: done\n"));
    assert.equal(terminal.length,1);
    const final=JSON.parse(terminal[0].split("\ndata: ")[1]);
    assert.ok(final.answer===t.answer && final.status===t.status && final.reason===t.reason);
    await checkAnswer(i);
    console.log("live",i+1);
  }
  await page.reload();
  await btn("History").click();
  await btn(turns[0].query.replace(/[<>&"']/g,"").slice(0,80)).click();
  await answers.nth(turns.length-1).waitFor();
  assert.equal(await answers.count(),turns.length);
  for(let i=0;i<turns.length;i++) await checkAnswer(i);
  console.log("PASS restored",turns.length,"turns",
              turns.reduce((n,t)=>n+t.sources.length,0),"passages");
} finally {
  await browser.close();
}
