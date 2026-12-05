import { expect, test } from "@playwright/test";
import { createWorkspace, nav, signup } from "../tests/helpers";

// Real authentication, Next proxy, FastAPI and PostgreSQL. The test-only server
// refuses generation before provider dispatch; this case must attempt none.
test("a saved brief leads to honest planning guidance and survives reload", async ({ page }) => {
  const generationRequests: string[] = [];
  const projectCreates: string[] = [];
  page.on("request", request => {
    const pathname = new URL(request.url()).pathname;
    if (request.method() === "POST" && /\/(pm-runs|architect-runs)\/?$/.test(pathname)) generationRequests.push(pathname);
    if (request.method() === "POST" && pathname === "/api/v1/projects") projectCreates.push(pathname);
  });
  const counters = await page.request.get("http://127.0.0.1:8001/__test/no-generation");
  expect(counters.status()).toBe(200);
  const before = await counters.json();
  try {
    await signup(page, `prototype-${Date.now()}@example.com`);
    await createWorkspace(page, "Prototype workflow");
    await expect(page.getByRole("heading", { name: "From brief to delivery", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Create project", exact: true })).toHaveText("Create project");
    await page.getByLabel("Project description", { exact: true }).fill("   ");
    await page.getByRole("button", { name: "Create project", exact: true }).click();
    await expect(page.getByRole("form", { name: "Create project", exact: true }).getByRole("alert")).toHaveText("Enter a project description.");
    expect(projectCreates).toHaveLength(0);

    const title = `CSV totals prototype ${Date.now()}`;
    const brief = `${title}\nA Python CLI that reads CSV from stdin and prints totals. Let the user review expected outputs before execution.`;
    await page.getByLabel("Project description", { exact: true }).fill(brief);
    const created = page.waitForResponse(response => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/projects");
    await page.getByRole("button", { name: "Create project", exact: true }).click();
    const response = await created;
    expect(response.status()).toBe(201);
    const project = await response.json();
    await expect(page).toHaveURL(new RegExp(`/projects/${project.id}$`));
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Project workflow", exact: true })).toBeVisible();
    await expect(page.locator(".original-description")).toHaveText(brief);
    await expect(page.getByRole("textbox", { name: "Product brief", exact: true })).toHaveValue(brief);
    await expect(page.getByRole("heading", { name: "Configure the Product Manager", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Generate Product Plan", exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Open Architecture", exact: true })).toHaveCount(0);

    const views = page.getByRole("navigation", { name: "Project planning views", exact: true });
    await views.getByRole("button", { name: "Architecture", exact: true }).click();
    await expect(page.locator(".workflow-context")).toContainText("Approve the saved architecture");
    await expect(page.getByText("Approve a Product Plan before requesting architecture.", { exact: false })).toBeVisible();
    await expect(page.getByRole("button", { name: "Generate Architecture", exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Open Execution Plan", exact: true })).toHaveCount(0);
    await views.getByRole("button", { name: "Task Graph", exact: true }).click();
    await expect(page.locator(".workflow-context")).toContainText("planning graph");
    await views.getByRole("button", { name: "Execution Plan", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Approve an architecture first", exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Create orchestration run", exact: true })).toBeDisabled();

    await page.reload();
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    await expect(page.locator(".original-description")).toHaveText(brief);
    await expect(page.getByRole("textbox", { name: "Product brief", exact: true })).toHaveValue(brief);
    await page.setViewportSize({ width: 390, height: 844 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await nav(page, "Projects");
    await expect(page.getByRole("link").filter({ has: page.getByRole("heading", { name: title, exact: true }) })).toBeVisible();
    expect(projectCreates).toHaveLength(1);
  } finally {
    expect(generationRequests).toEqual([]);
    const boundary = await page.request.get("http://127.0.0.1:8001/__test/no-generation");
    expect(boundary.status()).toBe(200);
    const after = await boundary.json();
    expect(after.provider_dependency_entries - before.provider_dependency_entries).toBe(0);
    expect(after.blocked_generation_posts - before.blocked_generation_posts).toBe(0);
  }
});
