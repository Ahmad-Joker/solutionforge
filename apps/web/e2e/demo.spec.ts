import { expect, test } from "@playwright/test";

import { bff } from "./helpers";

// The E2E API runs with SF_DEMO_ENABLED=true, so it seeds the shared demo organization on
// startup (workflow, evaluation run, live executions that wait for approval).

test("Try the demo opens the seeded org as a read-only guest", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("try-demo").click();
  await expect(page).toHaveURL(/\/o\/[0-9a-f-]{36}$/);
  const org = page.url().split("/o/")[1]!;
  await expect(page.getByTestId("demo-banner")).toBeVisible();
  await expect(page.getByTestId("org-name")).toHaveText(/public demo/);

  // The session lives in httpOnly cookies only: no credentials or tokens reach the page.
  expect(await page.evaluate(() => document.cookie)).not.toContain("sf_");

  // Approvals inbox: the seeded executions are waiting for a human.
  await page.getByRole("link", { name: /Approvals/ }).first().click();
  const approve = page.locator('[data-testid^="approve-"]').first();
  await expect(approve).toBeVisible({ timeout: 45_000 });
  // Deciding is refused, and the approval stays pending.
  await approve.click();
  await expect(page.getByText(/public demo is read-only/)).toBeVisible();
  await page.reload();
  await expect(page.locator('[data-testid^="approve-"]').first()).toBeVisible();

  // Execution timeline.
  const executions = await bff<{ id: string; status: string }[]>(page, "GET", `/orgs/${org}/executions?status=waiting`);
  expect(executions.length).toBeGreaterThan(0);
  await page.goto(`/o/${org}/executions/${executions[0]!.id}`);
  await expect(page.getByTestId("execution-status")).toHaveText("waiting");
  await expect(page.getByTestId("step-order")).toBeVisible();

  // Audit log (granted to the guest as a read).
  await page.getByRole("link", { name: "Audit log" }).click();
  await expect(page.getByText("workflow.created").first()).toBeVisible();

  // Writes through the BFF proxy are refused by the API.
  for (const [method, path, data] of [
    ["POST", `/orgs/${org}/workflows`, { name: "guest-workflow" }],
    ["PATCH", `/orgs/${org}`, { name: "renamed" }],
    ["POST", "/orgs", { name: "guest org" }],
  ] as const) {
    const res = await page.request.fetch(`/api/sf${path}`, {
      method,
      headers: { "x-sf-csrf": "1", "content-type": "application/json" },
      data: JSON.stringify(data),
    });
    expect(res.status(), `${method} ${path}`).toBe(403);
  }
});

test("the demo login route requires the CSRF header", async ({ page }) => {
  const res = await page.request.post("/api/auth/demo");
  expect(res.status()).toBe(403);
});
