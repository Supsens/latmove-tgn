const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs/promises");
const {pathToFileURL} = require("node:url");
const {createRequire} = require("node:module");
const root = path.resolve(__dirname, "..");
const {chromium} = createRequire(path.join(root,"dashboard/package.json"))("playwright");
(async function () {
  const edition = path.join(root,"delivery","observed-edition");
  const routeStudy = JSON.parse(await fs.readFile(path.join(root,"research","journal_review_policy","results.json")));
  const artifactDir = path.join(root,".build","observed-browser");
  const screenshots = !process.argv.includes("--no-screenshots");
  if (screenshots) await fs.mkdir(artifactDir,{recursive:true});
  const browser = await chromium.launch({channel:"chrome",headless:true});
  try {
    for (const width of [1440,390]) {
      const ctx = await browser.newContext({offline:true,viewport:{width,height:900}});
      const page = await ctx.newPage();
      const issues = [];
      page.on("pageerror",e=>issues.push(String(e)));
      page.on("console",m=>{if(m.type()==="error")issues.push(m.text());});
      page.on("request",r=>{if (/^https?:/.test(r.url())) issues.push(r.url());});
      await page.goto(pathToFileURL(process.argv[2] || path.join(edition,"Tracepoint-Paths.html")).href);
      await page.getByRole("heading",{name:"Observed authentication paths"}).waitFor();
      assert.equal(await page.title(),"Tracepoint · Observed paths");
      assert.equal(await page.locator("#return").isVisible(),false);
      assert.equal(await page.locator("#capture").inputValue(),"confirm");
      assert.equal(await page.locator("#method").inputValue(),"calibrated");
      for (const [capture,suffix] of [["confirm","-confirm"],["brief",""],["slow","-slow"]]) {
        await page.locator("#capture").selectOption(capture);
        const study = JSON.parse(await fs.readFile(path.join(edition,"evidence","study"+suffix,"summary.json")));
        const logs = (await fs.readFile(path.join(edition,"evidence","capture"+suffix,"passive.jsonl"),"utf8")).trim().split(/\r?\n/);
        const byID = new Map(logs.map(line=>[JSON.parse(line).event_id, /"timestamp_ns"\s*:\s*(\d+)/.exec(line)[1]]));
        for (const budget of [1,5,10]) {
          await page.locator("#budget").selectOption(String(budget));
          const showPolicy = capture === "confirm" && budget === 5;
          assert.equal(await page.locator("#routeCapPanel").isVisible(),showPolicy);
          if (showPolicy) {
            await page.getByRole("heading",{name:"Retrospective route-cap comparison"}).waitFor();
            await page.getByText(/Each policy spends five event-pair reviews per block/).waitFor();
            const expected = [];
            for (const [arm,name] of [["calibrated","Fitted ranker"],["native","Native timestamps"]]) {
              for (const [cap,label] of [["1","One"],["2","Two"],["5","Unlimited"]]) {
                const result = routeStudy.policies[arm][cap];
                expected.push([name,label,String(result.hits),String(result.distinct_routes_summed_across_blocks)]);
              }
            }
            assert.deepEqual(await page.locator("#routeCaps tr").evaluateAll(rows=>rows.map(
              row=>Array.from(row.cells,cell=>cell.textContent))),expected);
          }
          const arms = capture === "confirm" ? ["calibrated","legacy","native","agreement"] : ["legacy","native","agreement"];
          for (const [i,arm] of arms.entries()) {
            const r = study.comparison.find(r=>r.arm===arm && r.budget===budget);
            assert.equal(await page.locator("#comparison tr").nth(i).locator("td").last().textContent(),String(r.hits));
            await page.locator("#method").selectOption(arm);
            await page.locator("#block").selectOption("11");
            await page.locator("#pair").selectOption({index:31});
            const ids = await page.locator(".event dd").allTextContents();
            assert.equal(ids[2],byID.get(ids[1])); assert.equal(ids[5],byID.get(ids[4]));
            assert.ok((await page.locator("#reason").textContent()).includes("Elapsed"));
          }
        }
      }
      const comparisonFile = path.join(root,"research","journal_replication","results","comparison.csv");
      const replicationCSV = await fs.readFile(comparisonFile,"utf8").catch(e=>{if(e.code!=="ENOENT")throw e;});
      assert.equal(await page.locator("#replicationPanel").isVisible(),Boolean(replicationCSV));
      if (replicationCSV) {
        const [header,...raw] = replicationCSV.trim().split(/\r?\n/).map(line=>line.split(","));
        const records = raw.map(row=>Object.fromEntries(header.map((key,i)=>[key,row[i]])));
        await page.getByText("Compare the four workload cells").click();
        const tables = page.locator("#replicationCells table");
        assert.equal(await tables.count(),4);
        let i = 0;
        for (const [routes,letter] of [["primary","A"],["confirm","B"]]) {
          for (const [pace,speed] of [["primary","fast"],["slow","slow"]]) {
            const table = tables.nth(i++);
            assert.equal(await table.locator("caption").innerText(),"Route set "+letter+" · "+speed);
            const expected = ["native","calibrated","all-occurrences"].map((arm,j)=>{
              const row = records.find(r=>r.routes===routes && r.pace===pace && r.arm===arm);
              return [["Native timestamps","Fitted ranker","Fitted repeated-pair"][j],row.references,row.reviews,row.hits,row.routes_reviewed];
            });
            assert.deepEqual(await table.locator("tbody tr").evaluateAll(rows=>rows.map(
              row=>Array.from(row.cells,c=>c.textContent))),expected);
          }
        }
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
        await page.getByText("Compare the four workload cells").click();
      }
      const external = page.locator("#externalTransfer");
      assert.equal(await external.evaluate(el=>el.open),false);
      await external.locator("summary").click();
      const evidenceRoot = path.join(root,"research","journal_external");
      const externalJSON = async name=>JSON.parse(await fs.readFile(path.join(evidenceRoot,name),"utf8"));
      const readTable = table=>table.locator("tbody tr").evaluateAll(rows=>rows.map(r=>[...r.cells].map(c=>c.textContent)));
      const stageReport = await externalJSON("alibaba_attrition.json").catch(e=>{if(e.code!=="ENOENT")throw e;});
      if (await page.locator("#rpcTransfer table").count()) {
        await page.getByText(/These service calls carry no authentication or attack labels/).waitFor();
        for (const [i,[shard,file]] of [["0","alibaba_rpc.json"],["12","alibaba_followup.json"]].entries()) {
          const receipt = await externalJSON(file);
          const table = page.locator("#rpcTransfer table").nth(i);
          assert.equal(await table.locator("caption").textContent(),"Trace shard "+shard);
          const expected = ["native","calibrated","shortest_gap"].map((arm,j)=>{
            const s = stageReport[shard][arm], r = receipt.review[arm];
            return [["Native timestamps","Fitted ranker","Shortest gap"][j], ...[s.eligible,s.proposed,s.represented,r.hits,r.reviews].map(String)];
          });
          assert.deepEqual(await readTable(table),expected);
        }
      } else {
        await page.getByText("RPC transfer evidence is unavailable in this edition.").waitFor();
        if (stageReport) {
          const receipts = await Promise.all(["alibaba_rpc.json","alibaba_followup.json"].map(
            file => fs.access(path.join(evidenceRoot,file)).then(()=>true,()=>false)));
          assert.ok(receipts.includes(false),"RPC tables are missing despite available receipts");
        }
      }
      const windows = await fs.readFile(path.join(root,"research","journal_windows_transfer","captures.csv"),"utf8")
        .catch(e=>{if(e.code!=="ENOENT")throw e;});
      if (windows) {
        const [headers,...lines] = windows.trim().split(/\r?\n/).map(s=>s.split(","));
        const fields = ["capture","event_4624","matched_4624_any_join","named_cross_host_network_logons","two_hop_candidates"];
        assert.deepEqual(await readTable(page.locator("#windowsAudit table")),
          lines.map(row=>fields.map(key=>row[headers.indexOf(key)])));
      }
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await external.locator("summary").click();
      await page.getByText("Archived enterprise observations").click();
      const evidence = await page.locator("#evidence").textContent();
      const data = JSON.parse(evidence);
      if (data.lanl) assert.ok((await page.locator("#lanl").textContent()).includes(String(data.lanl.continuous_covered_terminals)));
      if (data.replay) {
        for (const [index,arm] of ["native","calibrated"].entries()) {
          const cells = await page.locator("#enterpriseReplay tr").nth(index+1).locator("td").allTextContents();
          assert.equal(cells[3],String(data.replay.arms[arm].reviewed_tagged));
        }
      }
      await page.getByText("Archived enterprise observations").click();
      await page.getByText("Score another passive log locally").click();
      await page.getByText("python -m scripts.observed_auth_replay score passive.jsonl scored --calibrated").waitFor();
      const queue = path.join(edition,"evidence","study-confirm","queues.csv");
      await page.locator("#file").setInputFiles(queue);
      await page.locator("#importStatus").filter({hasText:"scored entries"}).waitFor();
      await page.getByText(/Evidence status: scored candidates/).waitFor();
      assert.equal(await page.locator("#queueMethod").inputValue(),"calibrated");
      await page.locator("#queueMethod").selectOption("native");
      await page.locator("#queueBlock").selectOption("11");
      const expectedRows = (await fs.readFile(queue,"utf8")).trim().split(/\r?\n/).slice(1)
        .map(line=>line.split(",")).filter(r=>r[0]==="11" && r[1]==="native")
        .sort((a,b)=>Number(a[12])-Number(b[12])).map(r=>[r[0],r[1],r[12],r[3],r[4]]);
      assert.ok(expectedRows.length>20);
      const displayed = ()=>page.locator("#imported tr").evaluateAll(rows=>rows.slice(1).map(r=>[...r.cells].map(c=>c.textContent)));
      assert.deepEqual(await displayed(),expectedRows.slice(0,20));
      await page.locator("#nextPage").click();
      assert.deepEqual(await displayed(),expectedRows.slice(20,40));
      await page.locator("#prevPage").click();
      assert.equal(await page.locator("#imported tr").count(),21);
      await page.locator("#file").setInputFiles({name:"invalid.csv",mimeType:"text/csv",buffer:Buffer.from("wrong,columns")});
      await page.locator("#importStatus").filter({hasText:"Choose a queue CSV"}).waitFor();
      assert.equal(await page.locator("#queueControls").isVisible(),false);
      assert.equal(await page.locator("#imported tr").count(),0);
      const header = "block_id,arm,rank,first_event_id,terminal_event_id";
      const upload = text=>page.locator("#file").setInputFiles({name:"local.csv",mimeType:"text/csv",buffer:Buffer.from(text)});
      await upload(header+"\n2,native,1,first,terminal\n2,native,1,other,later");
      await page.getByText("Duplicate rank within one method and block.").waitFor();
      await upload(header+"\n2,native,1,first,terminal\n2,native,2,first,terminal");
      await page.getByText("Repeated event pair within one method and block.").waitFor();
      await upload(header+"\n2,native,1,repeated,repeated");
      await page.getByText("Choose a queue CSV produced by the local scorer.").waitFor();
      await upload(header+"\n0,shortest_gap,1,first,terminal");
      await page.locator("#importStatus").filter({hasText:"scored entries"}).waitFor();
      assert.equal(await page.locator("#queueMethod option:checked").textContent(),"Shortest gap");
      await upload(header);
      await page.getByText("local.csv contains zero scored entries.").waitFor();
      await page.getByText("Score another passive log locally").click();
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      await page.locator("#capture").selectOption("confirm");
      await page.locator("#method").selectOption("calibrated");
      await page.locator("#block").selectOption({value:"0"});
      await page.locator("#budget").selectOption("5");
      if (screenshots) await page.screenshot({path:path.join(artifactDir,"observed-"+width+".png"),fullPage:true});
      assert.deepEqual(issues,[]);
      await ctx.close();
    }
  } finally { await browser.close(); }
  console.log("Passed desktop and narrow offline comparisons, budgets, receipt IDs, native times, CSP and viewport checks.");
})().catch(e=>{ console.error(e);process.exitCode=1; });
