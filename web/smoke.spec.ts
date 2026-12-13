import { test, expect } from "@playwright/test";
test.use({ channel: "chrome", baseURL: "http://127.0.0.1:3000" });
test("inspect, approve, and replay a checkout incident", async ({ page }) => {
  test.setTimeout(150000);
  const keyErrors: string[] = [];
  page.on("console", (message) => {
    if (message.text().includes("children with the same key"))
      keyErrors.push(message.text());
  });
  await page.goto("/");
  const created = page.waitForResponse("**/api/demo");
  await page.getByText("New simulation").click();
  await expect(page.getByLabel("Incident history")).toHaveValue(
    String(await (await created).json()),
    { timeout: 15000 },
  );
  await expect(page.getByText("Awaiting approval")).toBeVisible({
    timeout: 30000,
  });
  const knowledge = page.getByRole("region", { name: "Knowledge" });
  await knowledge.getByText("Payment authorization timeouts").first().click();
  await expect(
    knowledge.getByText(/An upstream timeout on that span/),
  ).toBeVisible();
  await expect(knowledge.getByText("runbooks/payment.md:3-3")).toBeVisible();
  await knowledge.getByRole("button", { name: "Verify passage" }).click();
  await expect(knowledge.getByText("Exact passage confirmed")).toBeVisible();
  await knowledge.getByLabel("Search knowledge").fill("streak window");
  await knowledge.getByLabel("Source type").selectOption("code");
  await knowledge.getByRole("button", { name: "Search", exact: true }).click();
  await knowledge.getByText("health()").click();
  await expect(knowledge.getByText(/def health/)).toBeVisible();
  if (process.env.DEUCALION_CONNECTED === "1") {
    await expect(page.getByText("Moderate confidence")).toBeVisible();
    await expect(page.getByRole("link", { name: /Jaeger/ })).toBeVisible();
    await expect(page.getByText("Checkout deployment")).toHaveCount(0);
    await expect(page.getByText("Postgres activity")).toBeVisible();
  } else {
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
  }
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
  await knowledge.getByLabel("Search knowledge").fill("payment timeout");
  await knowledge.getByLabel("Source type").selectOption("incident");
  await knowledge.getByRole("button", { name: "Search", exact: true }).click();
  await expect(
    knowledge.getByText(/Verified incident INC-/).first(),
  ).toBeVisible();
  await page.getByText("Execution receipt").click();
  await expect(page.getByText("Action SHA-256")).toBeVisible();
  await page.getByText("Postmortem draft").click();
  await page.getByRole("button", { name: "Run inspector" }).click();
  await expect(
    page.getByRole("button", { name: /Knowledge search matched/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /Apply change applied/ }),
  ).toHaveCount(1);
  await expect(
    page.getByRole("button", { name: /Recovery check Verified/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Model costs" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Replay lab" }).click();
  await expect(page.getByText("Evidence rules")).toBeVisible();
  await expect(page.getByText("50/50 correct")).toBeVisible();
  await page.getByLabel("Replay set").selectOption("challenge");
  await expect(page.getByText("30/30 correct")).toBeVisible();
  await page.getByLabel("Case", { exact: true }).selectOption({ index: 29 });
  await expect(page.getByText("catalog • request burst")).toHaveCount(0);
  await page.getByRole("button", { name: "Run inspector" }).click();
  await page.getByRole("button", { name: "Simulate trace outage" }).click();
  await expect(
    page.getByRole("button", { name: /Diagnosis Inconclusive/ }),
  ).toBeVisible({ timeout: 30000 });
  await expect(
    page.getByRole("button", { name: /Investigation retry · attempt 2/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: /^\d+ issues$/ }).click();
  await page
    .getByRole("button", { name: /Payment trace unavailable · attempt 2/ })
    .click();
  await expect(page.getByText("Simulated payment trace outage")).toBeVisible();
  await page.getByRole("button", { name: "Incidents" }).click();
  await expect(page.getByText("Approve change")).toHaveCount(0);
  expect(keyErrors).toEqual([]);
});
