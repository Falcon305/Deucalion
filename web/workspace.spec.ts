import { test, expect } from "@playwright/test";

test.use({ channel: "chrome", baseURL: "http://127.0.0.1:3000" });
test("workspace sign-in, review and isolation", async ({ page }) => {
  test.skip(
    !process.env.TEST_OWNER_KEY,
    "Requires the private sandbox with temporary test accounts",
  );
  test.setTimeout(90000);
  async function signIn(key: string) {
    await page.getByLabel("Workspace key").fill(key);
    await page.getByRole("button", { name: "Sign in" }).click();
  }
  const logout = page.getByRole("button", { name: "Sign out" });
  const start = page.getByRole("button", { name: "New simulation" });
  const history = page.getByLabel("Incident history");
  await page.goto("/");
  await signIn("invalid");
  await expect(
    page.getByText("This key does not grant dashboard access."),
  ).toBeVisible();
  await signIn(process.env.TEST_OWNER_KEY!);
  await expect(page.getByText("north", { exact: true })).toBeVisible();
  await start.click();
  await expect(
    page.getByRole("button", { name: "Approve change" }),
  ).toBeVisible({ timeout: 30000 });
  const id = await history.inputValue();
  await logout.click();
  await signIn(process.env.TEST_VIEWER_KEY!);
  await expect(history).toHaveValue(id);
  await expect(page.getByText(/Only workspace owners/)).toBeVisible();
  await expect(page.getByText("Related passages at alert time")).toBeVisible();
  await expect(start).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Approve change" }),
  ).toHaveCount(0);
  await logout.click();
  await signIn(process.env.TEST_RESPONDER_KEY!);
  await expect(page.getByText("south", { exact: true })).toBeVisible();
  await expect(start).toBeEnabled();
  await expect(history.locator('option[value="' + id + '"]')).toHaveCount(0);
  await logout.click();
  await signIn(process.env.TEST_OWNER_KEY!);
  await expect(history).toHaveValue(id);
  await page.getByRole("button", { name: "Approve change" }).click();
  await expect(page.getByText("Execution receipt")).toBeVisible({
    timeout: 20000,
  });
  await page.reload();
  await expect(page.getByLabel("Workspace key")).toBeEnabled();
  await expect(history).toHaveCount(0);
});
