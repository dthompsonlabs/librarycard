import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, test } from "@playwright/test";

const PAGES = ["/", "/search?q=What margin do we aim for on bathrooms?", "/library", "/suggestions", "/activity", "/display"];
const LOOKS = [
  { name: "light", display: { theme: "light" } },
  { name: "dark", display: { theme: "dark" } },
  { name: "light, high contrast", display: { theme: "light", contrast: "high" } },
  { name: "dark, high contrast", display: { theme: "dark", contrast: "high" } },
  { name: "light, color-blind safe", display: { theme: "light", colors: "safe" } },
  { name: "dark, color-blind safe", display: { theme: "dark", colors: "safe" } },
  { name: "largest text, legible typeface", display: { text: "150", font: "legible" } },
];

let problems: string[] = [];
test.beforeEach(({ page }) => {
  problems = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));
});
test.afterEach(() => expect(problems).toEqual([]));

async function open(page: Page, path: string) {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
}

for (const look of LOOKS) {
  test(`every page is accessible and fits: ${look.name} @every-size`, async ({ page }) => {
    await page.addInitScript((value) => localStorage.setItem("librarycard-display", value), JSON.stringify(look.display));
    for (const path of PAGES) {
      await open(page, path);
      const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"]).analyze();
      expect(result.violations.map((v) => `${path} ${v.id}: ${v.nodes[0]?.target}`)).toEqual([]);
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
    }
  });
}

test("display settings are kept after a reload", async ({ page }) => {
  await open(page, "/display");
  await page.getByRole("radio", { name: "Dark" }).check();
  await page.getByRole("radio", { name: "Largest" }).check();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("html")).toHaveAttribute("data-text", "150");
  await page.getByRole("button", { name: "Reset all" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-text", "100");
});


const file = (name: string, text: string) => ({ name, mimeType: "text/plain", buffer: Buffer.from(text) });

test("the same question gives an assistant less than it gives you", async ({ page }) => {
  await open(page, "/search");
  await page.getByRole("button", { name: "What margin do we aim for on bathrooms?" }).click();
  await expect(page.getByRole("region", { name: "Results for You" })).toContainText("Pricing guide.md");
  const reader = page.getByRole("region", { name: "Results for Writing assistant" });
  await expect(reader).toContainText("Nothing here answers that reliably");
  await expect(reader.getByRole("link")).toHaveCount(0);
});

test("a citation opens the document at the exact words", async ({ page }) => {
  await open(page, "/search?q=What gloves should the crew wear at Alder Street?");
  await page.getByRole("region", { name: "Results for You" }).getByRole("link").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Alder Street kitchen brief.md");
  await expect(page.locator("mark")).toContainText("nitrile gloves");
  await expect(page.locator("mark")).toBeInViewport();
});

test("make a card with the keyboard, limit it, then cancel it", async ({ page }) => {
  await open(page, "/");
  await page.getByRole("button", { name: "New card" }).press("Enter");
  const dialog = page.getByRole("dialog");
  await page.getByLabel("Which assistant is it for?").fill("Browser test");
  await dialog.getByRole("checkbox", { name: /Handbook/ }).press("Space");
  await dialog.getByRole("button", { name: "Make the card" }).press("Enter");
  await expect(dialog.getByLabel("Settings to copy")).toContainText('"LIBRARYCARD_TOKEN": "lc_');
  const result = await new AxeBuilder({ page }).analyze();
  expect(result.violations.map((v) => v.id)).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("button", { name: "New card" })).toBeFocused();
  const card = page.getByRole("article", { name: "Browser test" });
  await expect(card.getByRole("checkbox", { name: "Finance" })).not.toBeChecked();
  await card.getByRole("checkbox", { name: "Handbook" }).click();
  await expect(card.getByRole("checkbox", { name: "Handbook" })).not.toBeChecked();
  await page.reload();
  await expect(card.getByRole("checkbox", { name: "Handbook" })).not.toBeChecked();
  await card.getByRole("button", { name: "Cancel card" }).click();
  await card.getByRole("button", { name: "Cancel it for good" }).click();
  await expect(card).toContainText("Cancelled");
});

test("add, update and delete a document", async ({ page }) => {
  await open(page, "/library");
  await page.getByRole("button", { name: "New collection" }).click();
  await page.getByLabel("Name").fill("Recipes");
  await page.getByRole("button", { name: "Make the collection" }).click();
  const shelf = page.getByRole("region", { name: "Recipes", exact: true });
  const input = shelf.locator("input[type=file]");
  await input.setInputFiles(file("soup.md", "Simmer the marmalade for an hour."));
  await expect(shelf.getByRole("status")).toHaveText("1 added.");
  await input.setInputFiles(file("soup.md", "Simmer the marmalade for two hours."));
  await expect(shelf.getByRole("status")).toHaveText("1 updated.");
  await page.getByRole("link", { name: "soup.md" }).click();
  await expect(page.locator(".page-text")).toContainText("two hours");
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete every version for good" }).click();
  await expect(page.getByRole("heading", { name: "Recipes" })).toBeVisible();
  await expect(page.getByRole("link", { name: "soup.md" })).toHaveCount(0);
  await input.setInputFiles(file("virus.exe", "x"));
  await expect(page.getByRole("alert")).toContainText("Add a .txt, .md or .pdf file");
  problems = problems.filter((text) => !text.includes("409"));
});

test("a server problem is explained and can be retried", async ({ page }) => {
  await page.route("**/api/activity", (route) => route.abort());
  await page.goto("/activity");
  await expect(page.getByRole("alert")).toContainText("Check that it is still running");
  await page.unroute("**/api/activity");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("table")).toBeVisible();
  problems = problems.filter((text) => !text.includes("ERR_FAILED"));
});

test("review a suggestion before it is saved", async ({ page }) => {
  await open(page, "/suggestions");
  await page.getByLabel("Title").fill("Glove rule");
  await page.getByRole("button", { name: "Save to Projects" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Nothing to review");
  await open(page, "/library");
  await expect(page.getByRole("link", { name: "Glove rule.md" })).toBeVisible();
});
