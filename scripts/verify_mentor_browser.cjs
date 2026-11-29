// Development smoke test for a *running* local mentor workbench. No cloud access.
const { createRequire } = require("node:module");
const { resolve, join } = require("node:path");
const { mkdir, readFile } = require("node:fs/promises");
const assert = require("node:assert/strict");
const root = resolve(__dirname, "..");
const { chromium } = createRequire(join(root, "dashboard", "package.json"))("playwright");
const port = Number(process.argv[2] || 8024);
if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error("Invalid local port");
const url = "http://127.0.0.1:" + port;
const out = resolve(process.argv[3] || join(root, "artifacts", "mentor-workbench"));
const exerciseReview=process.argv.includes("--exercise-qa-journal");
if(exerciseReview && port===8024) throw Error("Use an isolated --review-db and non-default QA port.");

(async () => {
  await mkdir(out, { recursive:true });
  const browser = await chromium.launch({ channel:"chrome", headless:true });
  try {
    for (const [device,width,height] of [["desktop",1402,1122],["mobile",390,844]]) {
      const page = await browser.newPage({ viewport:{width,height}, acceptDownloads:true });
      const issues=[];
      page.on("console",msg=>{if (["error","warning"].includes(msg.type())) issues.push(msg.text());});
      page.on("pageerror",err=>issues.push(String(err)));
      await page.goto(url);
      await page.locator("#case-body:not([hidden])").waitFor();
      assert.equal(await page.title(),"Alert review | Temporal Graph Lab");
      assert.equal(await page.locator("#cases .case-row").count(),7);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.screenshot({path:join(out,"analyst-"+device+".png")});
      if (exerciseReview && device==="desktop") {
        const caseId=await page.locator(".case-row[aria-pressed=true]").getAttribute("data-id");
        const note="Verification in an isolated journal: examined source, destination and threshold.";
        await page.getByLabel("Disposition",{exact:true}).selectOption("in_review");
        await page.getByLabel("Note",{exact:true}).fill(note);
        await page.locator(".case-row[data-id='"+caseId+"']").click();
        await page.waitForLoadState("networkidle");
        assert.equal(await page.getByLabel("Note",{exact:true}).inputValue(),note);
        await page.getByRole("button",{name:"Save review"}).click();
        await page.getByText("Saved in the local review journal.").waitFor();
        await page.reload();
        await page.locator(".case-row[data-id='"+caseId+"']").click();
        await page.locator("#history").getByText(note,{exact:true}).first().waitFor({state:"visible"});
        await page.getByLabel("Filter cases by status").selectOption("in_review");
        assert.ok(await page.locator(".case-row[data-id='"+caseId+"']").isVisible());
        console.log("Verified analyst note and disposition after reload in isolated journal");
      }
      await page.getByRole("navigation").getByRole("link",{name:"Research results"}).click();
      await page.getByText("GRU leads on average precision.",{exact:true}).waitFor();
      assert.equal(await page.title(),"Model comparison | Temporal Graph Lab");
      assert.equal(await page.locator(".rank-row").count(),8);
      assert.match(await page.locator(".rank-row").first().innerText(),/GRU[\s\S]*0.1458/);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.screenshot({path:join(out,"results-"+device+".png")});
      await page.getByRole("button",{name:"F1",exact:true}).click();
      assert.match(await page.locator(".rank-row").first().innerText(),/Base TGN[\s\S]*0.0789/);
      await page.getByText("Full comparison table & sources",{exact:true}).click();
      assert.ok(await page.getByText("0.3640",{exact:true}).isVisible());
      const downloadReady=page.waitForEvent("download");
      await page.getByRole("link",{name:"Export CSV",exact:true}).click();
      const download=await downloadReady;
      assert.equal(download.suggestedFilename(),"historical_benchmark.csv");
      const displayedCSV=await readFile(await download.path(),"utf8");
      assert.equal(displayedCSV,await readFile(join(root,"results_mentor","historical_benchmark.csv"),"utf8"));
      await page.getByRole("button",{name:"Recalculate from predictions"}).click();
      await page.getByText(/Recalculated: 3,064 shared events/).waitFor();
      assert.match(await page.locator("#recalc-status").innerText(),/0.1052 → 0.2143/);
      assert.ok(await page.locator("#fusion").getByText("0.2176",{exact:true}).isVisible());
      assert.equal(await page.locator("#xgb tbody tr").count(),3);
      assert.match(await page.locator("#xgb tbody tr").first().innerText(),/XGBoost[\s\S]*0.6317/);
      assert.ok(await page.locator("#kev").getByText("0.8755",{exact:true}).isVisible());
      await page.getByLabel("Training seed").selectOption("43");
      assert.equal(await page.locator("#flow tbody tr").count(),7);
      await page.getByLabel("Training seed").selectOption("44");
      assert.equal(await page.locator("#flow tbody tr").count(),1);
      await page.getByRole("navigation").getByRole("link",{name:"Computer replay"}).click();
      await page.getByText("Replay ready",{exact:true}).waitFor();
      await page.locator("#timeline-seek").press("End");
      await page.locator("#inspect-latest").click();
      assert.equal(await page.locator("#hosts button").count(),16);
      assert.ok(await page.locator("#event-inspector").isVisible());
      const actual=await (await page.request.get(url+"/api/demo")).json();
      const event=actual.events[actual.events.length-1];
      assert.equal((await page.locator("#event-source").innerText()).trim(),event.source_host);
      assert.equal((await page.locator("#event-destination").innerText()).trim(),event.destination_host);
      await page.getByRole("button",{name:"PC-10",exact:true}).click();
      assert.equal(await page.getByRole("button",{name:"PC-10",exact:true}).getAttribute("aria-pressed"),"true");
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
      await page.evaluate(()=>window.scrollTo(0,0));
      await page.screenshot({path:join(out,"replay-"+device+".png")});
      assert.deepEqual(issues,[]);
      console.log(device+": ranking, export byte equality, seed filter, replay inspection, overflow and console passed");
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
