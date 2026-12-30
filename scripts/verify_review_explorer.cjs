// Exercise the shipped research figure over file:// with the browser offline.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { createRequire } = require("node:module");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const root = path.resolve(__dirname, "..");
const edition = path.join(root, "delivery", "review-edition");
const { chromium } = createRequire(path.join(root, "dashboard/package.json"))("playwright");

async function main() {
  const source = await fs.readFile(path.join(edition, "evidence/prefix_budgets.csv"), "utf8");
  const [header, ...lines] = source.trim().split(/\r?\n/);
  const columns = header.split(",");
  const rows = lines.map(line => Object.fromEntries(line.split(",").map((v, i) => [columns[i], v])));
  const pngs = path.join(root, ".build", "review-edition-explorer-qa");
  await fs.mkdir(pngs, { recursive: true });
  const url = pathToFileURL(path.join(edition, "Review-Budget-Explorer.html")).href;
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    for (const [size, width, height] of [["desktop", 1360, 920], ["mobile", 390, 844]]) {
      const context = await browser.newContext({ offline: true, viewport: { width, height } });
      const page = await context.newPage(), issues = [];
      page.on("pageerror", e => issues.push(String(e)));
      page.on("console", m => { if (m.type() === "error") issues.push(m.text()); });
      page.on("request", r => { if (/^https?:/.test(r.url())) issues.push(r.url()); });
      await page.goto(url);
      assert.equal(page.url(), url);
      assert.equal(await page.title(), "Tracepoint · Review budget explorer");
      const base = page.getByRole("radio", { name: "5", exact: true });
      assert.ok(await base.isChecked());
      await page.screenshot({ path: path.join(pngs, size+".png"), fullPage: true });
      for (const budget of [1, 5, 10, 25, 50]) {
        const radio = page.getByRole("radio", { name: String(budget), exact: true });
        await radio.check();
        const expected = rows.filter(r => +r.budget === budget && +r.seed > 2027);
        const observed = await page.locator("#seed-rows tr").allTextContents();
        assert.equal(observed.length, 8);
        let totalGraph = 0, totalTree = 0, totalReferences = 0;
        for (let i = 0; i < 8; i++) {
          const trial = expected.filter(r => +r.seed === 2028+i);
          const tree = trial.find(r => r.arm === "path_xgb");
          const graph = trial.find(r => r.arm === "path_xgb_plus_frozen_tgnn");
          const cells = await page.locator("#seed-rows tr").nth(i).locator("th,td").allTextContents();
          assert.deepEqual(cells.slice(0,4), [tree.seed, tree.references, tree.hits, graph.hits]);
          assert.equal(+cells[4].replace("−","-"), +graph.hits - +tree.hits);
          totalTree += +tree.hits; totalGraph += +graph.hits; totalReferences += +tree.references;
        }
        assert.equal(await page.locator("#total").innerText(), totalGraph+" / "+totalReferences);
        assert.match(await page.locator("#comparison").innerText(), new RegExp("^"+totalTree+" recovered"));
        assert.equal(await page.getByRole("img").count(), 1);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      await base.focus(); await base.press("ArrowLeft");
      assert.ok(await page.getByRole("radio", { name: "1", exact: true }).isChecked());
      await page.getByText("How the comparison works", { exact: true }).click();
      assert.ok(await page.locator("details").getAttribute("open") !== null);
      const download = page.waitForEvent("download");
      await page.getByRole("button", { name: "Download figure data" }).click();
      const csv = await download;
      const exported = (await fs.readFile(await csv.path(), "utf8")).trim().split(/\r?\n/);
      assert.equal(csv.suggestedFilename(), "Tracepoint-Figure-Data.csv");
      assert.equal(exported.length, 46);
      assert.deepEqual(issues, []);
      await context.close();
    }
  } finally {
    await browser.close();
  }
}
main().then(() => console.log("Verified both viewports offline, all budgets, paired counts, keyboard and CSV."))
  .catch(error => { console.error(error); process.exitCode = 1; });
