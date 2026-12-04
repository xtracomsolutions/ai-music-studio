// End-to-end check of the Phase 2 Import Studio against a running stack.
// Usage: BASE_URL=http://localhost:3000 AUDIO_FILE=/path/tone.wav node e2e/import.mjs [screenshotDir]
// The backend's YouTube lookup must be reachable (or pointed at a stub via YOUTUBE_OEMBED_URL).
import { createRequire } from "node:module";
import assert from "node:assert/strict";

const { chromium } = createRequire(import.meta.url)("playwright");
const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const AUDIO = process.env.AUDIO_FILE;
const SHOTS = process.argv[2];
assert.ok(AUDIO, "Set AUDIO_FILE to a short audio file");

const v = (root) => ({
  getByRole: (...a) => root.getByRole(...a).filter({ visible: true }),
  getByLabel: (...a) => root.getByLabel(...a).filter({ visible: true }),
  getByText: (...a) => root.getByText(...a).filter({ visible: true }),
});
const step = (name) => console.log(`✓ ${name}`);
const shot = async (page, name) => SHOTS && page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });

const browser = await chromium.launch({
  args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
});
const errors = [];
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2, permissions: ["microphone"] });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(e.message));

  await page.goto(`${BASE}/register`);
  await v(page).getByLabel("Your name").fill("Import Tester");
  await v(page).getByLabel("Email").fill(`import-${Date.now()}@example.com`);
  await v(page).getByLabel("Password").fill("Studio2026!");
  await v(page).getByRole("button", { name: "Create account" }).click();
  await page.waitForURL(/\/dashboard$/);

  // Upload from the dashboard entry point
  await v(page).getByRole("link", { name: "Import audio" }).click();
  await page.waitForURL(/\/import\?tab=upload/);
  await v(page).getByRole("heading", { name: "Import Studio" }).waitFor();
  await page.getByLabel("Choose audio file").setInputFiles(AUDIO);
  await v(page).getByRole("img", { name: /^Waveform of / }).or(v(page).getByRole("slider", { name: /^Waveform of / })).first().waitFor();
  await v(page).getByText(/0:0[1-9]|0:[1-5]\d/).first().waitFor(); // duration detected locally
  step("file picked: local waveform and duration preview");
  await v(page).getByRole("button", { name: /^Play / }).click();
  await page.waitForFunction(() => [...document.querySelectorAll("audio")].some((a) => !a.paused || a.currentTime > 0));
  await v(page).getByRole("button", { name: /^Pause / }).click();
  step("local preview plays");
  assert.ok(await v(page).getByRole("button", { name: "Upload audio" }).isDisabled(), "upload disabled until rights confirmed");
  await v(page).getByLabel("Project title").fill("Uploaded Tone");
  await v(page).getByText("I own this audio or am authorised to use it").click();
  await shot(page, "p2-01-upload-ready");
  await v(page).getByRole("button", { name: "Upload audio" }).click();
  await page.waitForURL(/\/projects\/[0-9a-f-]+\/overview$/);
  await v(page).getByRole("heading", { name: "Uploaded Tone" }).waitFor();
  await v(page).getByText(/WAV · 0:0\d · .* · 44\.1 kHz · mono/).waitFor();
  step("upload creates project; overview lists the source with format details");
  const projectUrl = page.url();

  // Stored audio plays via a signed URL with a server-side waveform
  await v(page).getByRole("button", { name: /^Play tone/ }).click();
  await page.waitForFunction(() => [...document.querySelectorAll("audio")].some((a) => a.src.includes("/api/media/") && a.currentTime > 0));
  await v(page).getByRole("button", { name: /^Pause tone/ }).click();
  step("stored audio streams through a signed URL");
  await shot(page, "p2-02-project-sources");

  // Recording into the same project
  await v(page).getByRole("link", { name: "Add audio" }).click();
  await page.waitForURL(/\/import\?project=/);
  await v(page).getByRole("tab", { name: "Record" }).click();
  await v(page).getByRole("button", { name: "Start recording" }).click();
  await v(page).getByText("Recording", { exact: true }).waitFor();
  await page.waitForTimeout(1200);
  await v(page).getByRole("button", { name: "Pause" }).click();
  await v(page).getByText("Paused", { exact: true }).waitFor();
  const pausedAt = await page.getByTestId("record-timer").filter({ visible: true }).innerText();
  await page.waitForTimeout(800);
  assert.equal(await page.getByTestId("record-timer").filter({ visible: true }).innerText(), pausedAt, "timer holds while paused");
  await v(page).getByRole("button", { name: "Resume" }).click();
  await page.waitForTimeout(1200);
  await v(page).getByRole("button", { name: "Stop" }).click();
  await v(page).getByText("Recording finished. Listen back below.").waitFor();
  step("record, pause, resume, stop with fake microphone");
  assert.equal(await v(page).getByLabel("Project", { exact: true }).inputValue() !== "", true, "existing project preselected");
  await v(page).getByText("I own this audio or am authorised to use it").click();
  await shot(page, "p2-03-recording");
  await v(page).getByRole("button", { name: "Save recording" }).click();
  await page.waitForURL(projectUrl);
  await v(page).getByText("recording.webm").waitFor();
  step("recording saved to the existing project");

  // YouTube
  await page.goto(`${BASE}/import?tab=youtube`);
  await v(page).getByText(/does not download audio from YouTube/).waitFor();
  await v(page).getByLabel("YouTube link").fill("https://vimeo.com/1");
  await v(page).getByLabel("YouTube link").blur();
  await v(page).getByText("That isn't a YouTube video link.").waitFor();
  await v(page).getByLabel("YouTube link").fill("https://youtu.be/dQw4w9WgXcQ");
  await v(page).getByRole("button", { name: /Look up/ }).click();
  await v(page).getByText("E2E Stub Song").waitFor();
  assert.equal(await page.locator('iframe[src*="youtube-nocookie.com/embed/dQw4w9WgXcQ"]').count(), 1);
  step("YouTube link validated, metadata shown, privacy-enhanced embed");
  await shot(page, "p2-04-youtube");
  await v(page).getByRole("button", { name: "Create project from video" }).click();
  await page.waitForURL(/overview$/);
  await v(page).getByRole("heading", { name: "E2E Stub Song" }).waitFor();
  await v(page).getByText(/reference only, no audio/).waitFor();
  step("YouTube project created with reference-only source");

  // Delete a source
  await page.goto(projectUrl);
  await v(page).getByRole("button", { name: "Delete recording.webm" }).click();
  await v(page).getByRole("dialog").getByRole("button", { name: "Delete" }).click();
  await page.waitForFunction(() => !document.body.innerText.includes("recording.webm"));
  step("delete a source");

  // Dashboard reflects imports and storage
  await page.goto(`${BASE}/dashboard`);
  await v(page).getByRole("link", { name: "tone_440hz.wav" }).or(v(page).getByRole("link", { name: /\.wav$/ })).first().waitFor();
  const storage = await v(page).getByRole("meter", { name: "Storage used" }).getAttribute("aria-valuenow");
  assert.ok(storage !== null);
  step("dashboard lists recent imports");

  // Mobile import screen
  const m = await (await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, storageState: await ctx.storageState() })).newPage();
  await m.goto(`${BASE}/import`);
  await v(m).getByRole("button", { name: "Choose an audio file" }).waitFor();
  assert.equal(await m.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1), false);
  step("mobile import screen: file picker, no horizontal overflow");
  await shot(m, "p2-05-mobile-import");

  assert.deepEqual(errors, [], `page errors: ${errors.join("; ")}`);
  console.log("\nAll import end-to-end checks passed.");
} finally {
  await browser.close();
}
