// End-to-end smoke test of Phase 1 against a running stack.
// Usage: BASE_URL=http://localhost:3000 node e2e/smoke.mjs [screenshotDir]
import { createRequire } from "node:module";
// Resolved via require() so a globally installed Playwright also works.
const { chromium } = createRequire(import.meta.url)("playwright");
import assert from "node:assert/strict";

const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const SHOTS = process.argv[2];
const email = `e2e-${Date.now()}@example.com`;
const password = "Studio2026!";

const browser = await chromium.launch();
const errors = [];
const step = (name) => console.log(`✓ ${name}`);

// Next.js keeps recently visited routes mounted but hidden (React <Activity>), so
// queries are restricted to visible elements.
const v = (root) => ({
  getByRole: (...a) => root.getByRole(...a).filter({ visible: true }),
  getByLabel: (...a) => root.getByLabel(...a).filter({ visible: true }),
  getByText: (...a) => root.getByText(...a).filter({ visible: true }),
});

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));

  // Guarded route sends signed-out users to login, keeping where they were going.
  await page.goto(`${BASE}/library`);
  await page.waitForURL(/\/login\?next=%2Flibrary/);
  step("signed-out visit redirects to /login?next=");
  await shot(page, "01-login");

  // Register
  await v(page).getByRole("link", { name: "Create an account" }).click();
  await v(page).getByLabel("Your name").fill("Nicholas Tester");
  await v(page).getByLabel("Email").fill(email);
  await v(page).getByLabel("Password").fill(password);
  await v(page).getByRole("button", { name: "Create account" }).click();
  await page.waitForURL(/\/dashboard$/);
  await v(page).getByText("Turn any song into music you can play.").first().waitFor();
  await v(page).getByText("No projects yet").waitFor();
  step("register lands on an empty dashboard");
  await shot(page, "02-dashboard-empty");

  // Create a project from the dashboard
  await v(page).getByRole("button", { name: "New project" }).first().click();
  const dialog = v(page).getByRole("dialog");
  await v(dialog).getByLabel("Title").fill("Amazing Grace");
  await v(dialog).getByLabel("Artist").fill("John Newton");
  await v(dialog).getByLabel("Key").selectOption("G");
  await v(dialog).getByLabel("Time signature").selectOption("3/4");
  await v(dialog).getByLabel("Tempo (BPM)").fill("72");
  await v(dialog).getByLabel("Instrument").fill("Piano");
  await v(dialog).getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]+\/overview$/);
  await v(page).getByRole("heading", { name: "Amazing Grace" }).waitFor();
  await v(page).getByText("72 BPM").waitFor();
  step("create project and open its overview");
  await shot(page, "03-project-overview");

  // Edit details
  await v(page).getByRole("button", { name: "Edit details" }).click();
  await v(page).getByRole("dialog").getByLabel("Tempo (BPM)").fill("80");
  await v(page).getByRole("dialog").getByRole("button", { name: "Save changes" }).click();
  await v(page).getByText("80 BPM").waitFor();
  step("edit project details");

  // Favourite from header
  await v(page).getByRole("button", { name: "Add to favourites" }).click();
  await v(page).getByRole("button", { name: "Remove from favourites" }).waitFor();
  step("favourite a project");

  // A later-phase tab is an honest roadmap panel
  await v(page).getByRole("link", { name: /Piano roll/ }).click();
  await v(page).getByText("Interactive Piano Roll").waitFor();
  step("later-phase tabs show their phase");

  // Library: folder, second project, search, rename, duplicate, move, delete
  await v(page).getByRole("link", { name: "Library" }).first().click();
  await page.waitForURL(/\/library$/);
  await v(page).getByRole("button", { name: "New folder" }).click();
  await v(page).getByRole("dialog").getByLabel("Folder name").fill("Sunday Service");
  await v(page).getByRole("dialog").getByRole("button", { name: "Create" }).click();
  await v(page).getByRole("button", { name: /Sunday Service/ }).waitFor();
  step("create folder");

  await v(page).getByRole("button", { name: "New project" }).click();
  await v(page).getByRole("dialog").getByLabel("Title").fill("How Great Thou Art");
  await v(page).getByRole("dialog").getByLabel("Key").selectOption("Bb");
  await v(page).getByRole("dialog").getByRole("button", { name: "Create project" }).click();
  await page.waitForURL(/overview$/);
  await v(page).getByRole("link", { name: "Library" }).first().click();
  await page.waitForURL(/\/library$/);

  await v(page).getByLabel("Search").fill("thou");
  await v(page).getByRole("link", { name: "How Great Thou Art" }).waitFor();
  await page.waitForFunction(() => !document.body.innerText.includes("Amazing Grace"));
  step("search filters the library");
  await v(page).getByLabel("Search").fill("");
  await v(page).getByRole("link", { name: "Amazing Grace" }).waitFor();

  await v(page).getByLabel("Key").selectOption("Bb");
  await page.waitForFunction(() => !document.body.innerText.includes("Amazing Grace"));
  await v(page).getByLabel("Key").selectOption("");
  step("filter by key");

  const menu = (title) => v(page).getByRole("button", { name: `Actions for ${title}`, exact: true });
  await menu("How Great Thou Art").click();
  await v(page).getByRole("menuitem", { name: "Rename" }).click();
  await v(page).getByRole("dialog").getByLabel("Title").fill("How Great Thou Art (Live)");
  await v(page).getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await v(page).getByRole("link", { name: "How Great Thou Art (Live)" }).waitFor();
  step("rename via menu");

  await menu("Amazing Grace").click();
  await v(page).getByRole("menuitem", { name: "Duplicate" }).click();
  await v(page).getByRole("link", { name: "Amazing Grace (copy)" }).waitFor();
  step("duplicate via menu");

  await menu("Amazing Grace (copy)").click();
  await v(page).getByRole("menuitem", { name: "Move to folder" }).click();
  await v(page).getByRole("dialog").getByLabel("Folder").selectOption({ label: "Sunday Service" });
  await v(page).getByRole("dialog").getByRole("button", { name: "Move" }).click();
  await v(page).getByRole("button", { name: /Sunday Service/ }).click();
  await v(page).getByRole("heading", { name: "Sunday Service" }).waitFor();
  await v(page).getByRole("link", { name: "Amazing Grace (copy)" }).waitFor();
  await page.waitForFunction(() => !document.body.innerText.includes("How Great Thou Art (Live)"));
  step("move to folder and browse it");

  await v(page).getByRole("button", { name: /^All projects/ }).click();
  await shot(page, "04-library");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    (async () => {
      await menu("Amazing Grace").click();
      await v(page).getByRole("menuitem", { name: "Export bundle" }).click();
    })(),
  ]);
  assert.match(download.suggestedFilename(), /^Amazing-Grace\.ams\.json$/);
  step("export bundle downloads");

  await menu("How Great Thou Art (Live)").click();
  await v(page).getByRole("menuitem", { name: "Delete" }).click();
  await v(page).getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await page.waitForFunction(() => !document.body.innerText.includes("How Great Thou Art (Live)"));
  step("delete via menu");

  // Dashboard reflects real data
  await v(page).getByRole("link", { name: "Dashboard" }).first().click();
  await page.waitForURL(/\/dashboard$/);
  await v(page).getByRole("heading", { name: "Favourite songs" }).waitFor();
  await v(page).getByRole("link", { name: "Amazing Grace", exact: true }).first().waitFor();
  step("dashboard shows recent and favourite projects");
  await shot(page, "05-dashboard");

  // Settings persist
  await v(page).getByRole("link", { name: "Settings" }).first().click();
  await v(page).getByLabel("Chord notation").selectOption("solfege");
  await v(page).getByRole("button", { name: "Save preferences" }).click();
  await v(page).getByText("Preferences saved").waitFor();
  await page.reload();
  assert.equal(await v(page).getByLabel("Chord notation").inputValue(), "solfege");
  step("settings persist across reload");

  // Logout revokes the session
  await v(page).getByRole("button", { name: "Sign out" }).first().click();
  await page.waitForURL(/\/login$/);
  await page.goto(`${BASE}/dashboard`);
  await page.waitForURL(/\/login/);
  step("sign out returns to login");

  // Sign back in and land on the requested page
  await page.goto(`${BASE}/library`);
  await page.waitForURL(/\/login\?next=/);
  await v(page).getByLabel("Email").fill(email);
  await v(page).getByLabel("Password").fill(password);
  await v(page).getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/library$/);
  step("sign in returns to the requested page");

  // Mobile layout
  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true, storageState: await ctx.storageState() });
  const m = await mobile.newPage();
  m.on("pageerror", (e) => errors.push(e.message));
  await m.goto(`${BASE}/dashboard`);
  await v(m).getByRole("heading", { name: "Recent projects" }).waitFor();
  const bottomNav = v(m).getByRole("navigation", { name: "Main" }).last();
  assert.ok(await bottomNav.isVisible(), "mobile bottom nav visible");
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  assert.equal(overflow, false, "no horizontal overflow on mobile");
  step("mobile layout: bottom nav, no horizontal overflow");
  await shot(m, "06-mobile-dashboard");
  await m.goto(`${BASE}/library`);
  await v(m).getByRole("heading", { name: "My Music Library" }).waitFor();
  await shot(m, "07-mobile-library");

  assert.deepEqual(errors, [], `page errors: ${errors.join("; ")}`);
  console.log("\nAll end-to-end checks passed.");
} finally {
  await browser.close();
}
