// Playwright QA for the actual extracted Windows archive. Uses generated aliases only.
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {spawn, spawnSync} = require("node:child_process");
const {once} = require("node:events");
const {mkdtemp, readFile, rename, writeFile} = require("node:fs/promises");
const {createRequire} = require("node:module");
const path = require("node:path");
const net = require("node:net");
const os = require("node:os");
const root = path.resolve(__dirname, "..");
const {chromium} = createRequire(path.join(root,"dashboard/package.json"))("playwright");
const wait = ms => new Promise(resolve => setTimeout(resolve,ms));

async function sparePort() {
  const listener = net.createServer();
  await new Promise((ok, fail) => listener.once("error",fail).listen(0,"127.0.0.1",ok));
  const {port} = listener.address();
  await new Promise(ok => listener.close(ok));
  return port;
}

(async()=>{
  const extracted = path.resolve(process.env.TRACEPOINT_PILOT_VERIFY_PACKAGE);
  const py = path.join(extracted,"engine","python.exe");
  const privatePath = await mkdtemp(path.join(os.tmpdir(),"tracepoint-pilot-qa-"));
  const evidence = process.env.TRACEPOINT_PILOT_VERIFY_SCREENSHOTS || privatePath;
  const port = await sparePort(), url = "http://127.0.0.1:"+port;
  const args = ["-B","-m","scripts.tracepoint","--no-browser","--port",String(port),
    "--pilot-dir",privatePath,"--accept-sanitized-input"];
  const get = async endpoint => {
    const response = await fetch(url+"/api/ops/"+endpoint);
    assert.equal(response.status,200);
    return response.json();
  };
  const noConsent = spawnSync("cmd.exe",["/d","/c","OPEN-PILOT.cmd","--no-browser"],
    {cwd:extracted,encoding:"utf8",windowsHide:true,timeout:10000});
  assert.equal(noConsent.status,2);
  assert.match(noConsent.stderr,/only opens an explicitly opted-in pilot/);
  const requests=[],errors=[];
  let child,browser;
  let logs="";
  const boot = async () => {
    child=spawn(py,args,{cwd:extracted,windowsHide:true,stdio:["ignore","pipe","pipe"]});
    child.stdout.on("data",x=>{logs+=x;});
    child.stderr.on("data",x=>{logs+=x;});
    const started=Date.now();
    while(Date.now()-started < 20000){
      assert.equal(child.exitCode,null,logs);
      try{if((await get("health")).mode==="pilot")return Date.now()-started;}catch{}
      await wait(80);
    }
    throw Error("Pilot did not become ready. "+logs);
  };
  const stop = async () => {
    if(child && child.exitCode===null && !child.signalCode){
      const exited=once(child,"exit");
      child.kill(); // Force an actual abrupt process termination and reopen the journal.
      await exited;
    }
  };
  const make = (event_id,timestamp,source,destination,outcome,account="U-01") =>
    ({event_id,timestamp,source,destination,outcome,account,protocol:"Kerberos"});
  const ts=Math.floor(Date.now()/1000)-10;
  try {
    const startup_ms=await boot();
    const live=await get("readiness");
    assert.equal(live.source.state,"waiting");
    assert.deepEqual(live.model,{status:"unavailable",id:null,sha256:null,warm_up:null});
    assert.equal((await get("workspace")).summary.events,0);
    browser=await chromium.launch({channel:"chrome",headless:true});
    const page=await browser.newPage({viewport:{width:1440,height:900},acceptDownloads:true});
    page.setDefaultTimeout(12000);
    const monitor = page => {
      page.on("pageerror",e=>errors.push(String(e)));
      page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
      page.on("request",r=>{if(/^https?:/.test(r.url())&&new URL(r.url()).origin!==url)requests.push(r.url());});
    };
    monitor(page);
    await page.goto(url);
    await page.getByRole("heading",{name:"Operations overview"}).waitFor();
    assert.match(await page.title(),/Operations overview · Tracepoint/);
    const banner=page.getByRole("region",{name:"Pilot readiness"});
    await banner.getByText(/Model unavailable/).waitFor();
    assert.match(await banner.innerText(),/Authorized auth spool: waiting/);
    assert.equal(await page.getByRole("button",{name:"Import log"}).count(),0);
    assert.equal(await page.getByRole("button",{name:"Add event"}).count(),0);
    await page.screenshot({path:path.join(evidence,"pilot-empty-desktop.png")});
    const observations = [
      make("branch-0",ts-1,"H-03","H-01","success"),
      ...[1,2,3].map(i=>make("branch-"+i,ts+i,"H-01","H-02","failure")),
      ...[1,2,3].map(i=>make("sparse-"+i,ts+i,"H-09","H-10","failure","U-02")),
    ];
    const staging=path.join(privatePath,"spool","segment-001.jsonl.part");
    await writeFile(staging, observations.map(row=>JSON.stringify(row)+"\n").join(""));
    await wait(1000);
    assert.equal((await get("readiness")).source.rows_seen,0);
    const publication=Date.now();
    await rename(staging,staging.slice(0,-5));
    await banner.getByText(/7 accepted/).waitFor();
    const first_browser_visible_ms=Date.now()-publication;
    await page.getByRole("navigation").getByRole("link",{name:"Alert inbox"}).click();
    await page.getByLabel("Search alerts").fill("branch-3");
    await page.locator("#results tbody a").first().click();
    await page.getByText(/1 candidate predecessor observation/).waitFor();
    await page.getByText(/Rule · 3 failures \/ 5 min/).first().waitFor();
    await page.getByText(/Available /).first().waitFor();
    const branchUrl=page.url();
    await page.getByRole("button",{name:"Update review"}).click();
    const dialog=page.getByRole("dialog");
    await dialog.getByLabel("Status").selectOption("in_review");
    await dialog.getByLabel("Assignee").fill("Analyst-01");
    await dialog.getByLabel("Review note").fill("Synthetic case; needs corroboration.");
    await dialog.getByRole("button",{name:"Save review"}).click();
    await page.getByText("Synthetic case; needs corroboration.",{exact:true}).waitFor();
    const downloading=page.waitForEvent("download");
    await page.getByRole("link",{name:"Export case"}).click();
    const exported=JSON.parse(await readFile(await(await downloading).path(),"utf8"));
    assert.equal(exported.alert.id,"pilot:branch-3:failures");
    assert.deepEqual(exported.sequence_context.predecessor_event_ids,["pilot:branch-0"]);
    assert.equal(exported.history[0].note,"[omitted from pilot export]");
    assert.ok(exported.events.every(row=>row.source_ref.startsWith("spool:")&&row.available_at>=ts));
    const mobile=await browser.newPage({viewport:{width:390,height:844}});
    monitor(mobile);
    await mobile.goto(url+"/#/alerts/pilot%3Asparse-3%3Afailures");
    await mobile.getByText("No qualifying predecessor",{exact:true}).waitFor();
    assert.ok(await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await mobile.screenshot({path:path.join(evidence,"pilot-sparse-mobile.png")});
    await page.screenshot({path:path.join(evidence,"pilot-case-desktop.png")});
    await Promise.all([page.close(),mobile.close()]);
    await stop();
    const restart_ms=await boot();
    const reopened=await browser.newPage();
    monitor(reopened);
    await reopened.goto(branchUrl);
    await reopened.getByText("Synthetic case; needs corroboration.",{exact:true}).waitFor();
    assert.equal((await get("readiness")).source.delivered,7);
    assert.equal((await get("workspace")).summary.alerts,2);
    assert.deepEqual(errors,[]);
    assert.deepEqual(requests,[]);
    await reopened.close();
    await stop();
    const scorePath=path.join(privatePath,"spool","shadow-proof.jsonl");
    const shadows=Array.from({length:1101},(_,i)=>make("proof-"+i,ts-60+Math.floor(i/100),
      "H-"+String(i%10).padStart(2,"0"),"H-"+String((i+1)%10).padStart(2,"0"),
      i===1100?"unknown":"success"));
    await writeFile(scorePath,shadows.map(row=>JSON.stringify(row)+"\n").join(""));
    const journal=path.join(privatePath,"operations.sqlite");
    const digest=async file=>createHash("sha256").update(await readFile(file)).digest("hex");
    const before=await digest(journal);
    const replay=spawnSync(py,["-B","-m","scripts.tracepoint","--pilot-dir",privatePath,
      "--accept-sanitized-input","--legacy-auth-shadow-replay","shadow-proof.jsonl"],
      {cwd:extracted,encoding:"utf8",windowsHide:true,timeout:75000});
    assert.equal(replay.status,0,replay.stderr);
    const shadow=JSON.parse(replay.stdout);
    assert.equal(shadow.model_id,"legacy-auth-only-tgn-s42");
    assert.equal(shadow.input_rows,1101);
    assert.equal(shadow.scored,1100);
    assert.equal(shadow.warm_up_scored,1000);
    assert.equal(shadow.post_warm_up_scored,100);
    assert.equal(shadow.unknown_outcomes,1);
    assert.equal(shadow.case_writes,0);
    assert.equal(await digest(journal),before);
    console.log(JSON.stringify({startup_ms,restart_ms, first_browser_visible_ms,
      generated_records:7, rule_leads:2, reviewed_and_reopened_cases:1,
      browser_external_requests:requests.length, browser_errors:errors.length,
      browsers:["Chrome 1440x900","Chrome 390x844"],browser_tool:"Playwright (Browser plugin not listed)",
      legacy_auth_shadow_replay:shadow, status:"verified"}));
  } finally {
    if(browser)await browser.close();
    await stop();
  }
})().catch(err=>{process.exitCode=1;console.error(err);});
