// Copy into the disposable web directory before running. Uses invented fixtures only.
import { chromium } from "playwright";
import { strict as assert } from "node:assert";
import { pathToFileURL } from "node:url";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
assert.ok(existsSync("../.review-export") && !existsSync("../.git"));
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 390, height: 810 } });
page.setDefaultTimeout(8000);
const errors = [];
page.on("pageerror", e=>errors.push(e.message));
const file = pathToFileURL(resolve("../policy_review/review.html")).href;
await page.context().setOffline(true);
const open = async (selector, data) => {
  await page.locator(selector).setInputFiles({
    name: "fictional.json", mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(data)),
  });
};
const packet = (stage,evidence,response) => ({stage,evidence,response,token:"mock-test",attest:false});
const save = async () => {
  const button = page.getByRole("button",{name:"Save private response"});
  assert.ok(await button.isDisabled());
  await page.getByRole("checkbox").check();
  const done = page.waitForEvent("download");
  await button.click();
  const data = await done;
  let result="";
  for await(const chunk of await data.createReadStream()) result+=chunk;
  return JSON.parse(result);
};
try {
  await page.goto(file);
  const quote="Café 🐚\r\nOther students need a pass.";
  const documents={dock:{version:"v1",pages:{"3":"A🐾\r\n"+quote}}};
  await open("#packet",packet("sources",{dock:"v1"},{documents:[],rationale:""}));
  await open("#work input[type=file]",documents);
  await page.getByText("Approve this file").click();
  await page.getByLabel(/Rationale/).fill("Simulated.");
  assert.deepEqual((await save()).response.documents,["dock"]);
  const ref={state:"unresolved",intended:"unknown",population:"",effective_date:"",
             clauses:{},alternatives:[],exceptions:[],missing_facts:[],rationale:""};
  const question="May visitors enter the dock?";
  await open("#packet",packet("reference",{question,approved:["dock"]},ref));
  await open("#work input[type=file]",documents);
  await page.getByLabel("Reference state").selectOption("frozen");
  await page.getByLabel("Intended outcome").selectOption("answer");
  await page.getByLabel("Relevant population").fill("Visitors");
  await page.getByLabel(/Effective date/).fill("2026-05-30");
  await page.getByLabel("Clause key").fill("pass");
  await page.getByLabel("Requirement",{exact:true}).fill("Pass");
  await page.locator("#page").evaluate(el=>el.setSelectionRange(el.value.indexOf("Café"),el.value.length));
  await page.getByText("Add selected passage").click();
  await page.getByLabel(/Rationale/).fill("Synthetic exercise");
  const reference=(await save()).response;
  const source=reference.clauses.pass.locations[0];
  assert.equal(source.start,4);
  assert.equal(source.end,4+Array.from(quote).length);
  assert.equal(source.quote,quote);
  const variants={a:{status:"answer",answer:"[1] "+quote,sources:[source]}};
  const judgment={notes:"",excerpts:[{faithful:"unknown",current:"unknown",applicable:"unknown"}],
    coverage:{pass:{covered:"unknown",passages:[]}},material_omission:"unknown",
    contradiction:"unknown",unsupported_guidance:"unknown",appropriate_clarification:"na",
    appropriate_refusal:"na"};
  for(const stage of ["rating","adjudication"]){
    const evidence={question,reference,variants};
    if(stage==="adjudication")evidence.independent=[{a:judgment},{a:judgment}];
    await open("#packet",packet(stage,evidence,{a:judgment}));
    await page.getByRole("combobox",{name:"applicable",exact:true}).selectOption("no");
    await page.getByRole("combobox",{name:"covered",exact:true}).selectOption("yes");
    await page.getByLabel(/Passage numbers/).fill("1");
    await page.getByLabel(/Rationale/).fill("Simulated population mismatch");
    const reply=(await save()).response.a;
    assert.equal(reply.excerpts[0].applicable,"no");
    assert.deepEqual(reply.coverage.pass.passages,[1]);
  }
  assert.deepEqual(errors,[]);
  console.log("PASS four offline form stages and Unicode/CRLF coordinates");
} catch(e) {console.log(errors, await page.locator("#message").textContent(),await page.locator("h2").allTextContents());throw e;} finally { await browser.close(); }
