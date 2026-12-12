import { test, expect } from "@playwright/test";
test.use({ channel: "chrome", baseURL: "http://127.0.0.1:3000" });
test("inspect, approve, and replay a checkout incident", async ({ page }) => {
  test.setTimeout(150000);
  await page.goto("/");
  await page.getByText("New simulation").click();
  await expect(page.getByText("Awaiting approval")).toBeVisible({
    timeout: 30000,
  });
  await expect(page.getByText("High confidence")).toBeVisible();
  await page.getByRole("button", { name: /Deployment regression/ }).click();
  await expect(page.getByText("Contradicts", { exact: true })).toBeVisible();
  await page
    .getByRole("button", { name: /Checkout deployment Contradicts/ })
    .click();
  await expect(page.getByRole("dialog")).toContainText(
    "both checkout versions",
  );
  await page.getByLabel("Close").click();
  await page.getByRole("button", { name: /Upstream timeout/ }).click();
  await page.getByLabel("Toggle color theme").click();
  await expect(page.locator("html")).toHaveClass("dark");
  await page
    .getByRole("button", { name: /Payment authorization Supporting/ })
    .click();
  await expect(page.getByRole("dialog")).toContainText("upstream timeout");
  await page.getByLabel("Close").click();
  await page
    .getByLabel("Reviewer token")
    .fill(process.env.REVIEWER_TOKEN || "local-reviewer");
  await page.getByText("Approve change").click();
  await expect(page.getByText("Verified", { exact: true })).toBeVisible({
    timeout: 90000,
  });
  await page.getByText("Postmortem draft").click();
  await page.getByRole("button", { name: "Replay lab" }).click();
  await expect(page.getByText("Evidence rules")).toBeVisible();
});
