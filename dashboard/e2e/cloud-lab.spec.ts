import { expect, test } from "@playwright/test";

test("cloud dashboard renders persisted real SSH evidence with the trained bundle", async ({ page, request }) => {
  const api = "http://127.0.0.1:18115";
  const response = await request.get(`${api}/live/health`, {
    headers: { Authorization: "Bearer cloud-lab-reader" },
  });
  const health = await response.json();
  expect(health.mode).toBe("live");
  expect(health.counts.scored).toBe(5);
  await page.goto("/live");
  await page.getByLabel("API URL").fill(api);
  await page.getByLabel("Read-only token").fill("cloud-lab-reader");
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page.getByText("LIVE · tgn")).toBeVisible();
  await expect(page.getByRole("button", { name: "#5", exact: true })).toBeVisible();
  await expect(page.getByText(`bundle ${health.bundle_hash}`, { exact: true })).toBeVisible();
  await expect(page.locator("pre")).toContainText("Accepted");
  if (process.env.PHASE2_LAB_SCREENSHOT) {
    await page.screenshot({ path: process.env.PHASE2_LAB_SCREENSHOT, fullPage: true });
  }
});
