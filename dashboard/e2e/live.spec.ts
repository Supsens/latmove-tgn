import { expect, test } from "@playwright/test";
import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";

test("real fixture API scores independently and two read-only tabs reconnect", async ({ page, context, request }) => {
  const api = "http://127.0.0.1:18114";
  const python = resolve("..", ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
  const result = await promisify(execFile)(python, [resolve("..", "tests", "phase2", "forward_fixture.py")]);
  const event = JSON.parse(result.stdout);
  // Wait for inference before any browser subscribes.
  await expect.poll(async () => {
    const response = await request.get(`${api}/live/health`, {
      headers: { Authorization: "Bearer test-reader" },
    });
    return (await response.json()).counts.scored;
  }).toBe(1);

  for (const tab of [page, await context.newPage()]) {
    await tab.goto("/live");
    await tab.getByLabel("API URL").fill(api);
    await tab.getByLabel("Read-only token").fill("test-reader");
    await tab.getByRole("button", { name: "Connect", exact: true }).click();
    await expect(tab.getByText("DEMONSTRATION · tgn")).toBeVisible();
    await expect(tab.getByRole("button", { name: "#1", exact: true })).toBeVisible();
    await expect(tab.locator("pre")).toContainText("<script>");
    expect(await tab.evaluate(() => "injected" in window)).toBe(false);
  }
  const duplicate = await request.post(`${api}/live/events`, {
    headers: { Authorization: "Bearer test-writer" }, data: event,
  });
  expect((await duplicate.json()).duplicate).toBe(true);
  await page.getByRole("button", { name: "Disconnect", exact: true }).click();
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page.getByRole("button", { name: "#1", exact: true })).toBeVisible();
  const health = await request.get(`${api}/live/health`, {
    headers: { Authorization: "Bearer test-reader" },
  });
  expect((await health.json()).processing_sequence).toBe(1);
});
