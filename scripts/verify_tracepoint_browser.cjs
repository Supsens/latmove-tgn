// Full-stack, offline smoke check. Always starts its own DB and its own child server.
const assert = require("node:assert/strict");
const {spawn, spawnSync} = require("node:child_process");
const {mkdir, mkdtemp, readFile, writeFile} = require("node:fs/promises");
const {createRequire} = require("node:module");
const path = require("node:path");
const net = require("node:net");
const os = require("node:os");
const root = path.resolve(__dirname, "..");
const {chromium} = createRequire(path.join(root,"dashboard/package.json"))("playwright");
const delay = ms => new Promise(resolve => setTimeout(resolve,ms));
async function sparePort() {
  const s = net.createServer();
  await new Promise((ok,fail) => s.once("error",fail).listen(0,"127.0.0.1",ok));
  const port = s.address().port; await new Promise(ok=>s.close(ok)); return port;
}
(async()=>{
  const tmp = await mkdtemp(path.join(os.tmpdir(),"tracepoint-e2e-"));
  const out = process.env.TRACEPOINT_QA_OUTPUT || path.join(root,"artifacts","tracepoint"); await mkdir(out,{recursive:true});
  const port = await sparePort(), url = "http://127.0.0.1:"+port;
  const installed=process.env.TRACEPOINT_QA_PACKAGE;
  const runRoot=installed?path.resolve(installed):root;
  const py=installed?path.join(runRoot,"engine","python.exe"):path.join(root,".venv",process.platform === "win32"?"Scripts/python.exe":"bin/python");
  const proc = spawn(py,["-B","-m","scripts.tracepoint","--no-browser","--port",String(port),"--db",path.join(tmp,"ops.sqlite")],{cwd:runRoot,stdio:["ignore","pipe","pipe"],windowsHide:true});
  let logs="", browser;
  proc.stderr.on("data",d=>logs+=d); proc.stdout.on("data",d=>logs+=d);
  try {
    let ready=false;
    for(let i=0;i<180;i++){
      if(proc.exitCode!==null)throw Error("Server exited: "+logs);
      try{if((await (await fetch(url+"/api/ops/health")).json()).service==="tracepoint"){ready=true;break;}}catch{}
      await delay(250);
    }
    assert.ok(ready,"Isolated service did not become ready: "+logs);
    const reopen=db=>spawnSync(py,["-m","scripts.tracepoint","--no-browser","--port",String(port),
      "--db",path.join(tmp,db)],{cwd:runRoot,encoding:"utf8",windowsHide:true,timeout:15000});
    assert.equal(reopen("ops.sqlite").status,0,"Same workspace should reopen");
    assert.equal(reopen("different.sqlite").status,1,"Never silently open a different journal");
    if (process.env.TRACEPOINT_QA_JOURNAL) {
      const response=await fetch(url+"/research/observed");
      assert.equal(response.status,200);
      const served = Buffer.from(await response.arrayBuffer());
      assert.ok(served.equals(await readFile(process.env.TRACEPOINT_QA_JOURNAL)),
        "Default study route must serve the journal HTML");
    }
    browser=await chromium.launch({channel:"chrome",headless:true});
    const issues=[], external=[];
    for(const [device,width,height] of [["desktop",1440,1024],["mobile",390,844]]){
      const page=await browser.newPage({viewport:{width,height},acceptDownloads:true});
      page.setDefaultTimeout(12000);
      page.on("pageerror",e=>issues.push(String(e)));
      page.on("console",m=>{if(m.type()==="error")issues.push(m.text());});
      page.on("request",r=>{if(/^https?:/.test(r.url())&&new URL(r.url()).origin!==url)external.push(r.url());});
      const nav=page.getByRole("navigation");
      const metric=page.locator(".metric").filter({hasText:"Observed hosts"});
      const bounds=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
      await page.goto(url);
      await page.getByRole("heading",{name:"Operations overview"}).waitFor();
      assert.match(await metric.innerText(),/64/);
      assert.ok(await bounds());
      assert.equal(await page.getByRole("link",{name:/research results|leaderboard/i}).count(),0);
      await page.screenshot({path:path.join(out,"overview-"+device+".png"),fullPage:true});
      await page.getByRole("link",{name:"Inspect verified paths"}).click();
      await page.getByRole("heading",{name:"Observed authentication paths"}).waitFor();
      assert.equal(await page.locator("#capture").inputValue(),"confirm");
      assert.equal(await page.locator("#method").inputValue(),"calibrated");
      await page.locator("#capture").selectOption("slow");
      assert.match(await page.locator("#comparison").innerText(),/Native timestamps/);
      await page.locator("#return").click();
      await page.getByRole("heading",{name:"Operations overview"}).waitFor();
      const entry=page.getByRole("link",{name:"Open guided investigation"});
      await entry.focus(); await page.keyboard.press("Enter");
      await page.getByRole("heading",{name:"Guided investigation"}).waitFor();
      const choose=page.getByLabel("Earlier observation",{exact:true});
      const cases=page.getByRole("navigation",{name:"Archived investigations"});
      const archive=await (await fetch(url+"/api/ops/alerts/13438830")).json();
      const predecessors=archive.sequence_context.predecessor_event_ids;
      assert.equal(predecessors.length,2);
      const eventCard=page.locator(".guide-event").first();
      assert.ok((await eventCard.innerText()).includes(predecessors[0]));
      const branches=page.getByRole("list",{name:"Candidate earlier observations"}).getByRole("button");
      assert.equal(await branches.count(),2);
      await branches.nth(1).click();
      assert.equal(await choose.inputValue(),predecessors[1]);
      assert.equal(await eventCard.locator("code").textContent(),predecessors[1]);
      await branches.nth(0).focus(); await page.keyboard.press("Space");
      assert.equal(await choose.inputValue(),predecessors[0]);
      assert.equal(await eventCard.locator("code").textContent(),predecessors[0]);
      assert.ok(await branches.nth(0).evaluate(el=>el===document.activeElement));
      await choose.focus(); await page.keyboard.press("ArrowDown");
      await page.waitForFunction(id=>document.querySelector(".guide-event code")?.textContent===id,predecessors[1]);
      assert.equal(await branches.nth(1).getAttribute("aria-pressed"),"true");
      assert.ok(await choose.evaluate(el=>el===document.activeElement));
      assert.ok(await bounds());
      await page.screenshot({path:path.join(out,"guide-"+device+".png"),fullPage:true});
      await cases.getByRole("link",{name:"Case 12428700"}).click();
      await page.getByText("No qualifying predecessor",{exact:true}).waitFor();
      assert.equal(await choose.count(),0);
      assert.equal(await branches.count(),0);
      await page.getByText("Earlier link unavailable",{exact:true}).waitFor();
      await page.getByRole("link",{name:"Open full case"}).click();
      await page.getByRole("button",{name:"Update review"}).waitFor();
      await nav.getByRole("link",{name:"Overview",exact:true}).click();
      await page.getByLabel("Filter host topology").selectOption("alerts");
      const hostButton=page.locator("[data-node]").first(), host=await hostButton.getAttribute("data-node");
      await hostButton.click(); await page.getByRole("link",{name:/inspect asset/i}).click();
      await page.getByRole("heading",{name:host,exact:true}).waitFor();
      await nav.getByRole("link",{name:/alert inbox/i}).click();
      await page.getByLabel("Search alerts").fill("12428700");
      await page.locator("#results tbody a").first().click();
      const caseId="12428700";
      await page.getByRole("button",{name:"Update review"}).waitFor();
      const context=page.locator("section").filter({has:page.getByRole("heading",{name:"Observed two-hop context"})});
      await context.getByText("No qualifying predecessor",{exact:true}).waitFor();
      assert.match(await context.innerText(),/Initial access is unknown/);
      assert.ok(await bounds());
      await page.screenshot({path:path.join(out,"case-"+device+".png"),fullPage:true});
      if(device==="desktop"){
        const note="Checked the preceding authentication records; requesting corroboration.";
        await page.getByRole("button",{name:"Update review"}).click();
        const modal=page.getByRole("dialog");
        await modal.getByLabel("Status").selectOption("in_review");
        await modal.getByLabel("Assignee").fill("Demo analyst");
        await modal.getByLabel(/Review note/).fill(note);
        await modal.getByRole("button",{name:"Save review"}).click();
        await page.getByText(note,{exact:true}).waitFor();
        await page.reload(); await page.getByText(note,{exact:true}).waitFor();
        const d=page.waitForEvent("download");await page.getByRole("link",{name:"Export case"}).click();
        const pkg=JSON.parse(await readFile(await (await d).path(),"utf8"));
        assert.equal(pkg.alert.id,caseId); assert.equal(pkg.history.at(-1).note,note);
        assert.ok(pkg.events.some(e=>e.id===pkg.alert.event_id));
        assert.deepEqual(pkg.sequence_context.predecessor_event_ids,[]);
        await nav.getByRole("link",{name:/Activity/}).click();
        await page.getByText(note,{exact:true}).waitFor();
      }
      await nav.getByRole("link",{name:/alert inbox/i}).click();
      await page.getByLabel("Search alerts").fill("13438830");
      await page.locator("#results tbody a").first().click();
      await context.getByText(/2 candidate predecessor observations/).waitFor();
      assert.match(await context.innerText(),/Archived LANL authentication sample/);
      assert.match(await context.innerText(),/Initial access is unknown/);
      const events=context.locator("tbody tr");
      assert.equal(await events.count(),2);
      for(const [idx,previous] of ["13422420","13432410"].entries()) {
        assert.match(await events.nth(idx).locator("td").first().innerText(),new RegExp(previous));
        assert.match(await events.nth(idx).locator("td").last().innerText(),/13438830/);
      }
      if(device==="mobile"){
        const gaps=await context.locator("td").evaluateAll(cells=>cells.map(c=>{
          const ctx=document.createElement("canvas").getContext("2d");
          ctx.font=getComputedStyle(c,"::before").font;
          return parseFloat(getComputedStyle(c).paddingLeft)-ctx.measureText(c.dataset.label).width;
        }));
        assert.ok(gaps.every(gap=>gap>=6),"Mobile labels overlap the observed hosts");
      }
      assert.ok(await bounds());
      await context.screenshot({path:path.join(out,"two-hop-"+device+".png")});
      await page.close();
    }
    const page=await browser.newPage();page.setDefaultTimeout(90000);
    await page.goto(url);
    page.on("pageerror",e=>issues.push(String(e)));
    page.on("request",r=>{if(/^https?:/.test(r.url())&&new URL(r.url()).origin!==url)external.push(r.url());});
    await page.getByRole("button",{name:"Import log"}).click();
    const importer=page.getByRole("dialog");
    await importer.locator("#log-file").setInputFiles({name:"invalid.jsonl",mimeType:"application/x-ndjson",buffer:Buffer.from('{"password":"must-not-send"}')});
    await importer.getByRole("alert").getByText(/Line 1/).waitFor();
    assert.equal((await(await fetch(url+"/api/ops/workspace")).json()).summary.events,87);
    await importer.getByRole("button",{name:"Preview five-record example"}).click();
    await importer.getByText(/5 records · 3 hosts/).waitFor();
    assert.equal(await importer.locator("#log-file").inputValue(),"");
    await page.screenshot({path:path.join(out,"import-preview.png")});
    await importer.getByRole("button",{name:"Import 5 records"}).click();
    await importer.getByText(/5 new in workspace · 0 new alerts/).waitFor();
    await importer.getByRole("button",{name:"Done"}).click();
    await page.getByRole("button",{name:"Add event"}).click();
    const modal=page.getByRole("dialog");await modal.getByLabel("Source host").fill("QA-SOURCE");
    await modal.getByLabel("Destination host").fill("QA-TARGET");
    await modal.getByLabel("Account").fill("qa-alias");await modal.getByLabel("Protocol").fill("Kerberos");
    await modal.getByRole("button",{name:"Add event"}).click();await modal.waitFor({state:"hidden"});
    let workspace=await (await fetch(url+"/api/ops/workspace")).json();
    assert.ok(workspace.hosts.some(h=>h.id==="QA-SOURCE"));
    const firstSecond=Math.ceil(Date.now()/1000)+1;
    const rows=Array.from({length:3},(_,i)=>({event_id:"isolated-"+i,timestamp:firstSecond+Math.floor(i/2),
      source:"QA-SOURCE",destination:"QA-TARGET",protocol:"Kerberos",account:"qa-alias",outcome:"failure"}));
    const input=path.join(tmp,"events.jsonl");await writeFile(input,rows.map(r=>JSON.stringify(r)).join("\n"));
    const submit=()=>spawnSync(py,["-m","scripts.tracepoint_import",input,"--port",String(port)],
      {cwd:runRoot,encoding:"utf8",windowsHide:true,timeout:90000});
    const batch=submit();assert.equal(batch.status,0,batch.stderr);assert.equal(JSON.parse(batch.stdout).recorded,3);
    const retry=submit();assert.equal(retry.status,0,retry.stderr);assert.equal(JSON.parse(retry.stdout).duplicates,3);
    await page.getByRole("button",{name:"Import log"}).click();
    await importer.locator("#log-file").setInputFiles(input);
    await importer.getByRole("button",{name:"Import 3 records"}).click();
    await importer.getByText(/0 new in workspace · 0 new alerts · 3 duplicates/).waitFor();
    await importer.getByRole("button",{name:"Done"}).click();
    workspace=await (await fetch(url+"/api/ops/workspace")).json();
    const rule=workspace.alerts.find(a=>a.detector==="Repeated authentication failures");
    assert.ok(rule);const detail=await(await fetch(url+"/api/ops/alerts/"+encodeURIComponent(rule.id))).json();
    assert.equal(detail.events.length,3);
    const stamp=new Date((firstSecond+20)*1000).toISOString();
    const xml='<Events>'+[1,2,3].map(i=>'<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><Provider Name="Microsoft-Windows-Security-Auditing"/><EventID>4625</EventID><TimeCreated SystemTime="'+stamp+'"/><EventRecordID>'+i+'</EventRecordID><Channel>Security</Channel><Computer>PRIVACY-TEST-DEST</Computer></System><EventData><Data Name="WorkstationName">PRIVACY-TEST-ORIGIN</Data><Data Name="TargetUserName">PRIVACY-TEST-ACCOUNT</Data></EventData></Event>').join('')+'</Events>';
    const importedXml={name:'event-viewer.xml',mimeType:'application/xml',buffer:Buffer.from(xml)};
    const previewWindows=async()=>{
      await page.getByRole('button',{name:'Import log'}).click();
      await importer.locator('#log-file').setInputFiles(importedXml);
      await importer.getByText(/pseudonymized locally. Skipped/).waitFor();
      assert.ok(!(await importer.innerText()).includes('PRIVACY-TEST'));
      await importer.getByRole('button',{name:'Import 3 records'}).click();
    };
    await previewWindows();
    await importer.getByText(/3 new in workspace · 1 new alerts/).waitFor();
    await importer.getByRole('button',{name:'Done'}).click();
    await previewWindows();
    await importer.getByText(/0 new in workspace · 0 new alerts · 3 duplicates/).waitFor();
    await importer.getByRole('button',{name:'Done'}).click();
    workspace=await(await fetch(url+'/api/ops/workspace')).json();
    assert.ok(!JSON.stringify(workspace).includes('PRIVACY-TEST'));
    assert.deepEqual(issues,[]);assert.deepEqual(external,[]);
    console.log("Passed: desktop + mobile, graph -> asset -> case, empty and populated observed two-hop context, note/reload/export/activity, real intake, batch alert and retry, no external requests. Screenshots:",out);
  }finally{
    if(browser)await browser.close();
    if(proc.exitCode===null)proc.kill();
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
