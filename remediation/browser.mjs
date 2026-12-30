import { chromium } from "playwright";
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const mode = process.argv[2],
  origin = process.env.AUTH_URL;
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 360, height: 850 } });
page.setDefaultTimeout(15000);
await page.route("**/*", (r) =>
  new URL(r.request().url()).origin === origin ? r.continue() : r.abort(),
);
page.on("response", (res) => {
  if (res.status() >= 400)
    console.log(
      "HTTP",
      new URL(res.url()).pathname.split("/").slice(0, 3).join("/"),
      res.status(),
    );
});
const btn = (name) => page.getByRole("button", { name, exact: true });
const answers = page.locator(".prose-answer");
const alerts = page.locator("main").getByRole("alert");
const text = (s) => page.getByText(s, { exact: true });
const dog = "Can I bring my dog to campus?";
const grade = "What's the process to appeal or reappraise a grade?";
const vague = "Can I appeal?";
const weather = "What is tomorrow's weather forecast?";
async function fit(stage) {
  const sizes = [];
  for (const width of [360, 390, 1280]) {
    await page.setViewportSize({ width, height: 850 });
    const actual = await page.evaluate(
      () => document.documentElement.scrollWidth,
    );
    sizes.push(actual);
    assert.equal(actual, width);
  }
  console.log(stage, sizes.join("/"));
}
async function submit(q) {
  await page.locator("textarea").fill(q);
  await btn("Send").click();
}
async function ask(q, expected, check = false) {
  const count = await answers.count(),
    start = Date.now();
  await submit(q);
  if (check) {
    await btn("Stop generating").waitFor();
    await fit("pending");
    assert.equal(await answers.count(), count);
  }
  await Promise.race([
    answers.nth(count).waitFor({ timeout: 225000 }),
    alerts
      .last()
      .waitFor({ timeout: 225000 })
      .then(() => {
        throw Error("unexpected alert");
      }),
  ]);
  const value = await answers.nth(count).textContent();
  assert.match(value, expected);
  assert.doesNotMatch(
    await page.locator("body").innerText(),
    /Grounded|Go to the dean now|You must still apply/,
  );
  console.log("turn", count + 1, "ok", Date.now() - start, "ms");
  return value;
}
async function reset() {
  await btn("New question").click();
  await answers.first().waitFor({ state: "detached" });
}
async function login() {
  await page.goto(origin + "/signin");
  const user = randomUUID() + "@example.invalid",
    pw = randomUUID() + "@Z9";
  const fill = async () => {
    await page.locator("input[name=email]").fill(user);
    await page.locator("input[name=password]").fill(pw);
    await page.locator("button[type=submit]").click();
  };
  await btn("Sign up").click();
  await fill();
  await btn("Continue to sign in").click();
  await fill();
  await btn("History").waitFor();
  assert.ok(
    (await (await page.request.get(origin + "/api/auth/session")).json()).user
      .id,
  );
  console.log("authenticated");
}
async function restore(title, original) {
  await page.reload();
  await btn("History").click();
  await btn(title).click();
  await answers.nth(original.length - 1).waitFor();
  assert.deepEqual(await answers.allTextContents(), original);
  console.log("restored", original.length);
}
async function deletion() {
  await btn("History").click();
  await page.route(
    "**/api/conversations/*",
    (r) => r.fulfill({ status: 500 }),
    { times: 1 },
  );
  await btn("Delete conversation").first().click();
  await page.getByText(/Could not delete conversation/).waitFor();
  assert.ok(await answers.count());
  await btn("Delete conversation").first().click();
  await answers.first().waitFor({ state: "detached" });
  await btn("History").click();
  await text("No saved conversations yet.").waitFor();
  console.log("delete failure retained thread, confirmed delete cleared it");
}
try {
  await page.goto(origin);
  assert.equal(
    (await page.request.get(origin + "/api/auth/session")).status(),
    200,
  );
  await page.getByRole("link", { name: "Sign in" }).waitFor();
  await page.getByText(/Unofficial/).first().waitFor();
  await page.locator("textarea").waitFor();
  console.log("guest", mode);
  if (mode === "live") {
    const passage = await ask(dog, /during work hours/, true);
    assert.match(passage, /working animals/);
    await text("Read passage").first().click();
    const url = await page
      .getByRole("link", { name: "Open original policy" })
      .first()
      .getAttribute("href");
    assert.match(url, /^https:\/\/www.yorku.ca\/.*pets-on-campus/);
    assert.equal(
      await page.locator("blockquote").first().textContent(),
      passage.slice(4),
    );
    await fit("original link and exact passage");
    await reset();
    await ask(
      "How can I get an exam accommodation for a disability and request a religious observance rescheduling?",
      /formal final exam/,
    );
    await ask(vague, /decision/);
    await ask(grade, /reappraisal/i);
    await ask("What is the deadline for that?", /policy or procedure/);
    await reset();
    await submit(grade);
    await btn("Stop generating").click();
    await page.getByText(/Stopped\. No answer/).waitFor();
    assert.equal(await answers.count(), 0);
    await reset();
    await ask(
      weather,
      /^I could not find sufficient evidence in the university policy corpus to answer confidently\.$/,
    );
    await login();
    const saved = await ask(dog, /work hours/);
    await restore(dog, [saved]);
    await deletion();
  } else if (mode === "fixtures") {
    await login();
    const rows = JSON.parse(readFileSync("../tests/outcomes.json", "utf8")),
      values = [];
    for (const [key, , expected] of rows) {
      const value = await ask(
        dog,
        expected === "refused"
          ? /^I could not find sufficient evidence.*confidently\.$/
          : expected === "answer"
            ? /work hours/
            : /\?$/,
      );
      values.push(value);
      console.log(key, expected);
    }
    await restore(dog, values);
    assert.equal(await text("Read passage").count(), 1);
    await text("Read passage").first().click();
    await fit("reloaded");
    await reset();
    await ask(
      "Can I borrow items from the library?",
      /^I could not find sufficient evidence in the university policy corpus to answer confidently\.$/,
    );
    console.log("empty retrieval");
  } else if (mode === "restart" || mode === "compose") {
    await ask(
      weather,
      /^I could not find sufficient evidence in the university policy corpus to answer confidently\.$/,
    );
  } else {
    await submit(dog);
    await page
      .getByText(/unavailable or the connection/)
      .waitFor({ timeout: 60000 });
    assert.equal(await answers.count(), 0);
    console.log("terminal unavailable");
  }
  console.log("PASS", mode);
} catch (error) {
  console.log("alerts", await page.locator("[role=alert]").allTextContents());
  throw error;
} finally {
  await browser.close();
}
