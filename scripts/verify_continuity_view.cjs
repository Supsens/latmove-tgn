const assert = require("node:assert/strict");
const { readFile, mkdir, mkdtemp } = require("node:fs/promises");
const os = require("node:os");
const net = require("node:net");
const path = require("node:path");
const { spawn, execFileSync } = require("node:child_process");
const { createRequire } = require("node:module");
const { pathToFileURL } = require("node:url");
const root = path.resolve(__dirname, "..");
const { chromium } = createRequire(path.join(root,"dashboard/package.json"))("playwright");
const edition = path.join(root,"delivery","continuity-edition");
const artifacts = path.join(root,".build","continuity-browser");
async function start(overrides) {
  const listener = net.createServer();
  await new Promise(resolve=>listener.listen(0,"127.0.0.1",resolve));
  const port = listener.address().port;
  await new Promise(resolve=>listener.close(resolve));
  const server = spawn(path.join(root,".venv","Scripts","python.exe"),["-B","-m","scripts.tracepoint","--no-browser","--port",String(port),...overrides],{cwd:root,windowsHide:true,stdio:"ignore"});
  const url = "http://127.0.0.1:"+port;
  try {
    for(let i=0;i<240;i++) {
      if(server.exitCode!==null) throw Error("Workstation exited "+server.exitCode);
      try { if((await fetch(url+"/api/ops/health")).ok) return {server,url}; } catch {}
      await new Promise(resolve=>setTimeout(resolve,250));
    }
    throw Error("Workstation readiness timed out");
  } catch(error) {server.kill();throw error;}
}
async function check() {
  const tmp=await mkdtemp(path.join(os.tmpdir(),"continuity-qa-"));
  const example=path.join(tmp,"scored.json");
  execFileSync(path.join(root,".venv","Scripts","python.exe"),["-B","-m","scripts.continuity_replay","--out",example],{cwd:root,windowsHide:true});
  const local=JSON.parse(await readFile(example,"utf8"));
  const raw=JSON.parse(await readFile(path.join(edition,"evidence","lanl_cases.json"),"utf8"));
  await mkdir(artifacts,{recursive:true});
  const browser=await chromium.launch({channel:"chrome",headless:true});
  const servers=[], issues=[];
  try {
    const demo=await start(["--db",path.join(tmp,"demo.sqlite")]); servers.push(demo.server);
    const pilot=await start(["--pilot-dir",path.join(tmp,"pilot"),"--accept-sanitized-input"]); servers.push(pilot.server);
    const pilotPage=await browser.newPage();await pilotPage.goto(pilot.url);
    await pilotPage.getByRole("heading",{name:"Operations overview"}).waitFor();
    assert.equal(await pilotPage.getByRole("link",{name:"Explore archived study"}).count(),0);
    assert.equal((await fetch(pilot.url+"/research/continuity")).status,404);
    await pilotPage.close();
    for(const [mode,width,height] of [["workstation",1440,960],["standalone",390,844]]) {
      const offline=mode==="standalone", context=await browser.newContext({offline,viewport:{width,height},acceptDownloads:true});
      const page=await context.newPage();
      page.on("pageerror",err=>issues.push(String(err)));
      page.on("console",msg=>{if(msg.type()==="error")issues.push(msg.text());});
      page.on("request",req=>{if(/^https?:/.test(req.url())&&(offline||new URL(req.url()).origin!==demo.url))issues.push(req.url());});
      if(offline) await page.goto(pathToFileURL(path.join(edition,"Tracepoint-Study.html")).href);
      else {
        await page.goto(demo.url);const link=page.getByRole("link",{name:"Explore archived study"});
        await link.focus();await page.keyboard.press("Enter");
      }
      await page.getByRole("heading",{name:"Archived LANL sign-ins"}).waitFor();
      assert.equal(await page.title(),"Tracepoint · Authentication study");
      assert.equal(await page.locator("#arm").inputValue(),"continuity");
      assert.equal(await page.locator("#return").isVisible(),!offline);
      for(const id of ["arm","shift","rank"]) {
        const select=page.locator("#"+id), values=await select.locator("option").evaluateAll(opts=>opts.map(o=>o.value));
        await select.selectOption(values.at(-1));
      }
      const arm=await page.locator("#arm").inputValue(),shift=await page.locator("#shift").inputValue(), rank=await page.locator("#rank").inputValue();
      const expected=raw.cases.find(r=>r.arm===arm&&r.shift_start==shift&&r.rank==rank);
      const lead=await page.locator("#lead").innerText();
      for(const event of [expected.first,expected.terminal]) assert.ok(lead.includes(String(event.event_id)));
      await page.locator("#lead summary").click();assert.ok(await page.getByRole("table",{name:"Ranks of the selected candidate"}).isVisible());
      await page.locator("#ab").selectOption("50");
      assert.ok((await page.locator("#archiveResults").innerText()).includes("250,050"));
      await page.screenshot({path:path.join(artifacts,mode+".png"),fullPage:true});
      for(const [section,label] of [["synt","Synthetic evaluation"],["hist","Earlier misses"]]) {
        const btn=page.getByRole("button",{name:label}); await btn.focus();await page.keyboard.press("Enter");
        assert.equal(await btn.getAttribute("aria-pressed"),"true"); assert.ok(await page.locator("#"+section).isVisible());
        if(section==="synt") {
          const t=await page.getByRole("table",{name:"Synthetic exact prefix comparison"}).innerText();
          assert.match(t,/Continuity\s+39\s+80/);await page.locator("#seed").selectOption("2036");
          await page.locator("#sb").selectOption("1");
        } else {
          assert.match(await page.locator("#historicalResults").innerText(),/Pair in one background chain\s+11/);
          await page.locator("#oldSeed").selectOption("2028");
        }
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      }
      const download=page.waitForEvent("download");await page.locator("#download").click();
      const file=await download;
      assert.equal(file.suggestedFilename(),"tracepoint-hist-evidence.json");
      assert.ok(JSON.parse(await readFile(await file.path(),"utf8")).misses.length>0);
      await page.getByRole("button",{name:"Score a log"}).click();
      assert.match(await page.locator("#run").innerText(),/SCORE-LOG.cmd/);
      await page.locator("#scoredFile").setInputFiles(example);
      await page.locator("#replayArm").waitFor();
      const pick=local.shifts[0].arms.continuity.cases[0];
      await page.locator("#replayResult summary").first().click();
      assert.ok((await page.locator("#replayResult").innerText()).includes(pick.first_event_id));
      await page.locator("#replayShift").selectOption("1");
      assert.match(await page.locator("#replayResult").innerText(),/No pair entered/);
      await page.locator("#scoredFile").setInputFiles({name:"invalid.json",mimeType:"application/json",buffer:Buffer.from("{}")});
      await page.getByText(/Could not read scorer output/).waitFor();
      assert.equal(await page.locator("#replayResult").count(),0);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      await context.close();
    }
    assert.deepEqual(issues,[]); console.log("Passed workstation and offline mobile navigation, archived pair IDs, results, local CLI score import, empty queues, browser download, network isolation, and private pilot exclusion.");
  } finally { for(const server of servers)server.kill();await browser.close(); }
}
check().catch(err=>{console.error(err);process.exitCode=1;});
