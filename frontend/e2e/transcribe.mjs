// End-to-end check of Phase 3 AI transcription against a running stack (API + worker + web).
// Usage: BASE_URL=http://localhost:3000 AUDIO_FILE=/path/song.ogg node e2e/transcribe.mjs [screenshotDir]
// AUDIO_FILE should be a real song of 10 s to a few minutes. A worker must be running.
import { createRequire } from "node:module";
import assert from "node:assert/strict";

const { chromium, devices } = createRequire(import.meta.url)("playwright");
const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const AUDIO = process.env.AUDIO_FILE;
const SHOTS = process.argv[2];
assert.ok(AUDIO, "Set AUDIO_FILE to an audio file");

const v = (root) => ({
  getByRole: (...a) => root.getByRole(...a).filter({ visible: true }),
  getByLabel: (...a) => root.getByLabel(...a).filter({ visible: true }),
  getByText: (...a) => root.getByText(...a).filter({ visible: true }),
});
const step = (name) => console.log(`✓ ${name}`);
const shot = async (page, name) => SHOTS && page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });

const browser = await chromium.launch();
const errors = [];
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto(`${BASE}/register`);
  await v(page).getByLabel("Your name").fill("Transcription Tester");
  await v(page).getByLabel("Email").fill(`transcribe-${Date.now()}@example.com`);
  await v(page).getByLabel("Password").fill("Studio2026!");
  await v(page).getByRole("button", { name: "Create account" }).click();
  await page.waitForURL(/\/dashboard$/);

  await page.goto(`${BASE}/import?tab=upload`);
  await page.getByLabel("Choose audio file").setInputFiles(AUDIO);
  await v(page).getByLabel("Project title").fill("Transcription Test");
  await v(page).getByText("I own this audio or am authorised to use it").click();
  await v(page).getByRole("button", { name: "Upload audio" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]+\/overview$/);
  const projectUrl = page.url();
  step("audio uploaded into a new project");

  // Start and follow live progress (Server-Sent Events through the Next.js proxy).
  const sse = page.waitForResponse((r) => r.url().includes("/progress") && r.headers()["content-type"]?.startsWith("text/event-stream"));
  await v(page).getByRole("button", { name: /^Transcribe / }).click();
  await v(page).getByRole("progressbar", { name: "Transcription progress" }).waitFor();
  await sse;
  step("transcription queued; progress stream connected");

  const seen = new Set();
  const deadline = Date.now() + 5 * 60_000;
  let shotTaken = false;
  while (Date.now() < deadline) {
    const bar = v(page).getByRole("progressbar", { name: "Transcription progress" });
    if (!(await bar.count())) break;
    seen.add(await bar.getAttribute("aria-valuenow"));
    if (!shotTaken && Number(await bar.getAttribute("aria-valuenow")) > 20) {
      await v(page).getByText(/\[notes\]|\[tempo\]/).first().waitFor({ timeout: 60_000 }).catch(() => {});
      await shot(page, "p3-01-progress");
      shotTaken = true;
    }
    await page.waitForTimeout(250);
  }
  assert.ok(seen.size >= 3, `progress moved live without reloading (${[...seen].join(", ")})`);
  step(`live progress updates: ${[...seen].join("% → ")}%`);

  await v(page).getByText("Overall confidence", { exact: true }).first().waitFor({ timeout: 60_000 });
  await v(page).getByRole("list", { name: "Detected chords" }).waitFor();
  const chords = await v(page).getByRole("list", { name: "Detected chords" }).locator("li").allInnerTexts();
  assert.ok(chords.length > 2, "chords listed");
  const bpm = await v(page).getByText(/^\d+ BPM$/).first().innerText();
  step(`results: ${bpm}, chords ${chords.slice(0, 6).join(" ")}`);
  // Project details were filled in from the analysis.
  await v(page).getByText(/^\d+ BPM$/).nth(1).waitFor();
  await shot(page, "p3-02-results");

  const [download] = await Promise.all([page.waitForEvent("download"), v(page).getByRole("link", { name: /MIDI/ }).click()]);
  const midiPath = await download.path();
  const header = (await import("node:fs")).readFileSync(midiPath).subarray(0, 4).toString();
  assert.equal(header, "MThd", "downloaded a Standard MIDI File");
  const [xmlDl] = await Promise.all([page.waitForEvent("download"), v(page).getByRole("link", { name: /MusicXML/ }).click()]);
  const xml = (await import("node:fs")).readFileSync(await xmlDl.path(), "utf8");
  assert.match(xml, /<score-partwise/);
  step("MIDI and MusicXML download");

  await v(page).getByRole("button", { name: /Processing log/ }).click();
  await v(page).getByText(/\[save\]/).first().waitFor();
  step("processing log visible");

  await page.goto(`${BASE}/dashboard`);
  await v(page).getByText("No transcriptions running.", { exact: false }).waitFor();
  step("dashboard queue empty after completion");

  // Mobile layout of the results
  const mobile = await browser.newContext({ ...devices["iPhone 13"], storageState: await ctx.storageState() });
  const m = await mobile.newPage();
  m.on("pageerror", (e) => errors.push(e.message));
  await m.goto(projectUrl);
  await v(m).getByText("Overall confidence", { exact: true }).first().waitFor();
  const overflow = await m.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert.ok(overflow <= 1, `no horizontal overflow on mobile (${overflow}px)`);
  await shot(m, "p3-03-mobile-results");
  step("mobile results without horizontal overflow");

  assert.deepEqual(errors, [], "no page errors");
  console.log("All transcription checks passed");
} finally {
  await browser.close();
}
