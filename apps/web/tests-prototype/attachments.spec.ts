import { expect, test, type Page } from "@playwright/test";
import { createWorkspace, signup } from "../tests/helpers";

// Real native File inputs, authenticated app and PostgreSQL. Authored files are
// test inputs; neither these inputs nor saved briefs are AI generation evidence.
let generationRequests: string[];
let githubRequests: string[];
let before: { blocked_generation_posts: number; provider_dependency_entries: number };

test.beforeEach(async ({ page }) => {
  generationRequests = []; githubRequests = [];
  page.on("request", request => {
    const url = new URL(request.url());
    if (request.method() === "POST" && /\/(pm-runs|architect-runs)\/?$/.test(url.pathname)) generationRequests.push(url.pathname);
    if (url.hostname === "github.com" || url.hostname.endsWith(".github.com")) githubRequests.push(url.hostname);
  });
  const boundary = await page.request.get("http://127.0.0.1:8001/__test/no-generation");
  expect(boundary.status()).toBe(200); before = await boundary.json();
  await signup(page, `attachments-${Date.now()}@example.com`);
  await createWorkspace(page, "Attachment workflow");
});

test.afterEach(async ({ page }) => {
  expect(generationRequests).toEqual([]);
  expect(githubRequests).toEqual([]);
  const boundary = await page.request.get("http://127.0.0.1:8001/__test/no-generation");
  expect(boundary.status()).toBe(200);
  const after = await boundary.json();
  expect(after.blocked_generation_posts - before.blocked_generation_posts).toBe(0);
  expect(after.provider_dependency_entries - before.provider_dependency_entries).toBe(0);
});

async function saveBrief(page: Page, expected: string) {
  const created = page.waitForResponse(response => response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/projects");
  await page.getByRole("button", { name: "Create project", exact: true }).click();
  const response = await created;
  expect(response.status()).toBe(201);
  const project = await response.json();
  expect(project.description).toBe(expected.trim());
  await expect(page).toHaveURL(new RegExp(`/projects/${project.id}$`));
  await expect(page.locator(".original-description")).toHaveText(expected.trim());
  await page.reload();
  await expect(page.getByRole("textbox", { name: "Product brief", exact: true })).toHaveValue(expected.trim());
}

test("selected documents and source files require explicit import and persist as editable brief text", async ({ page }) => {
  const brief = `Attached CLI project ${Date.now()}\nPrepare a CSV totals tool.`;
  const requirements = "# Requirements\nRead CSV from stdin and print totals.\n";
  const source = "import csv\nprint('Review this source before use')\n";
  const description = page.getByLabel("Project description", { exact: true });
  await description.fill(brief);
  await expect(page.getByRole("button", { name: "Attach project files", exact: true })).toBeEnabled();
  await page.getByLabel("Project files", { exact: true }).setInputFiles([
    { name: "requirements.md", mimeType: "text/markdown", buffer: Buffer.from(requirements) },
    { name: "main.py", mimeType: "application/octet-stream", buffer: Buffer.from(source) },
  ]);
  const preview = page.getByRole("region", { name: "Selected project files", exact: true });
  await expect(preview.getByRole("heading", { name: "Review selected files", exact: true })).toBeVisible();
  await expect(preview.locator("pre").nth(0)).toHaveText(requirements);
  await expect(preview.locator("pre").nth(1)).toHaveText(source);
  await expect(description).toHaveValue(brief);
  await expect(page.getByRole("button", { name: "Create project", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "Import into brief", exact: true }).click();
  const expected = `${brief}\n\nAttached file: requirements.md\n${requirements}\n\nAttached file: main.py\n${source}`;
  await expect(description).toHaveValue(expected);
  await expect(preview).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Create project", exact: true })).toBeEnabled();
  const edited = `${expected}\nOnly use this source as input for human review.`;
  await description.fill(edited);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await saveBrief(page, edited);
});

test("unsupported, binary and oversized selections preserve the draft and staged files", async ({ page }) => {
  const form = page.getByRole("form", { name: "Create project", exact: true });
  const description = form.getByLabel("Project description", { exact: true });
  const input = form.getByLabel("Project files", { exact: true });
  const brief = "Preserve this project brief.";
  let projectPosts = 0;
  page.on("request", request => { if (request.method() === "POST" && new URL(request.url()).pathname === "/api/v1/projects") projectPosts++; });
  await description.fill(brief);
  await input.setInputFiles({ name: "saved.md", mimeType: "text/markdown", buffer: Buffer.from("Keep this staged document.") });
  const preview = page.getByRole("region", { name: "Selected project files", exact: true });
  await expect(preview).toBeVisible();
  for (const invalid of [
    { name: "document.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.7"), message: "unsupported file" },
    { name: "mismatch.md", mimeType: "image/png", buffer: Buffer.from("Looks like text"), message: "file type is not supported as text" },
    { name: "large.txt", mimeType: "text/plain", buffer: Buffer.alloc(40001, "a"), message: "40,000-byte file limit" },
    { name: "long.txt", mimeType: "text/plain", buffer: Buffer.alloc(10001, "a"), message: "10,000-character brief limit" },
    { name: "binary.txt", mimeType: "text/plain", buffer: Buffer.from([0, 1, 2]), message: "binary content is not supported" },
    { name: "invalid.txt", mimeType: "text/plain", buffer: Buffer.from([255]), message: "could not read UTF-8 text" },
    { name: "renamed.txt", mimeType: "text/plain", buffer: Buffer.from("%PDF-1.7\nNot extracted text"), message: "PDF extraction is not supported" },
  ]) {
    await input.setInputFiles({ name: invalid.name, mimeType: invalid.mimeType, buffer: invalid.buffer });
    await expect(form.getByRole("alert")).toContainText(invalid.message);
    await expect(description).toHaveValue(brief);
    await expect(preview.locator("pre")).toHaveText("Keep this staged document.");
  }
  await input.setInputFiles(Array.from({ length: 5 }, (_, index) => ({ name: `extra-${index}.txt`, mimeType: "text/plain", buffer: Buffer.from("Another document") })));
  await expect(form.getByRole("alert")).toContainText("at most 5 files");
  await preview.getByRole("button", { name: "Remove saved.md", exact: true }).click();
  await expect(preview).toHaveCount(0);
  await description.fill("a".repeat(9990));
  await input.setInputFiles({ name: "notes.md", mimeType: "text/markdown", buffer: Buffer.from("Additional requirements") });
  await expect(preview).toContainText("nothing will be truncated");
  await expect(form.getByRole("button", { name: "Import into brief", exact: true })).toBeDisabled();
  await expect(description).toHaveValue("a".repeat(9990));
  await description.fill(brief);
  await form.getByRole("button", { name: "Import into brief", exact: true }).click();
  await expect(description).toHaveValue(`${brief}\n\nAttached file: notes.md\nAdditional requirements`);
  expect(projectPosts).toBe(0);
});

test("GitHub references validate locally and import explicitly without fetching a repository", async ({ page }) => {
  const brief = `Repository project ${Date.now()}\nReview this repository as a project reference.`;
  const description = page.getByLabel("Project description", { exact: true });
  await description.fill(brief);
  await page.getByRole("button", { name: "Add GitHub reference", exact: true }).click();
  const reference = page.getByRole("region", { name: "GitHub repository reference", exact: true });
  await expect(reference).toContainText("not fetched, cloned or analyzed");
  const input = reference.getByRole("textbox", { name: "Repository URL", exact: true });
  await input.fill("https://example.com/owner/repo");
  await reference.getByRole("button", { name: "Import reference", exact: true }).click();
  await expect(reference.getByRole("alert")).toContainText("Enter a repository URL");
  await expect(description).toHaveValue(brief);
  await input.fill("https://github.com/owner/repo?tab=readme");
  await reference.getByRole("button", { name: "Import reference", exact: true }).click();
  await expect(reference.getByRole("alert")).toContainText("without credentials, query parameters or fragments");
  await input.fill("https://github.com/owner/repo");
  await description.fill("a".repeat(9990));
  await reference.getByRole("button", { name: "Import reference", exact: true }).click();
  await expect(reference.getByRole("alert")).toContainText("exceed 10,000 characters");
  await expect(description).toHaveValue("a".repeat(9990));
  await description.fill(brief);
  await reference.getByRole("button", { name: "Import reference", exact: true }).click();
  const expected = `${brief}\n\nGitHub repository reference: https://github.com/owner/repo`;
  await expect(description).toHaveValue(expected);
  await expect(reference).toHaveCount(0);
  await saveBrief(page, expected);
});
