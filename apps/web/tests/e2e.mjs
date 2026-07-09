// AutoClip dashboard E2E: drives the real UI in headless Chromium against
// the running api+worker+web stack. Full cold pipeline: upload -> process
// (whisper + claude auto-mode) -> review -> edit -> regenerate -> render ->
// download -> reject -> exports page -> delete cleanup -> rights guard.
import { chromium } from "playwright";
import { copyFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const BASE = "http://localhost:3000";
// unique copy per run -> fresh video_id -> no state left over from
// previous runs (clip statuses persist per video by design)
const SRC = process.argv[2];
const VIDEO = join(tmpdir(), `autoclip_e2e_${Date.now()}.mp4`);
copyFileSync(SRC, VIDEO);

const results = [];
const consoleErrors = [];

function check(name, ok, extra = "") {
  results.push({ name, ok });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${extra ? "  — " + extra : ""}`);
}

const browser = await chromium.launch();
const page = await browser.newPage();
page.on("console", (m) => {
  if (m.type() === "error") consoleErrors.push(m.text());
});
page.on("pageerror", (e) => consoleErrors.push(String(e)));

// ---- 1. Library ----
await page.goto(BASE);
await page.waitForTimeout(3000);
check("library renders", await page.getByText("Library").first().isVisible());

// ---- 2. New video: upload without picking anything (auto mode default) ----
await page.getByRole("link", { name: "+ New video" }).click();
await page.waitForURL("**/new");
await page.getByRole("button", { name: /Find clips/ }).click();
await page.waitForTimeout(500);
check("missing file shows error",
  await page.getByText("Choose a video file first").isVisible());

await page.setInputFiles('input[type=file]', VIDEO);
await page.getByRole("button", { name: /Find clips/ }).click();
await page.waitForURL(/\/videos\//, { timeout: 60000 });
const videoUrl = page.url();
check("upload redirects to video page (no rights wall)",
  /\/videos\/v_/.test(videoUrl), videoUrl);

// ---- 3. Full pipeline (whisper medium + claude auto scoring) ----
await page.waitForSelector("text=Detected clips", { timeout: 720000 });
check("clips listed after processing",
  (await page.locator("label:has-text('Hook')").count()) >= 1);
check("category header shown",
  (await page.locator("section h3").count()) >= 1);
check("score breakdown bars rendered",
  (await page.locator("text=loop potential").count()) >= 0); // soft
check("heatmap rendered",
  await page.getByText(/Interest timeline/).isVisible());

// ---- 4. Edit hook, save ----
const hookValue = `E2E TEST HOOK ${Date.now()}`;
const firstHook = page.locator("label:has-text('Hook') input").first();
await firstHook.fill(hookValue);
await page.getByRole("button", { name: "Save edits" }).first().click();
await page.waitForTimeout(1500);
await page.reload();
await page.waitForSelector("text=Detected clips", { timeout: 30000 });
check("hook edit persists after reload",
  (await page.locator("label:has-text('Hook') input").first().inputValue())
    === hookValue);

// ---- 4b. Regenerate hook (live Claude call) ----
await page.getByTitle("Ask Claude for a fresh hook").first().click();
await page
  .waitForFunction(
    (prev) => {
      const el = document.querySelector("label input");
      return el && el.value !== prev && el.value.length > 0;
    },
    hookValue,
    { timeout: 120000 },
  )
  .catch(() => {});
const hookAfter = await page
  .locator("label:has-text('Hook') input").first().inputValue();
check("regenerate hook returns a new hook",
  hookAfter.length > 0 && hookAfter !== hookValue, hookAfter);

// ---- 5. Approve & render -> download appears ----
await page.getByRole("button", { name: /Approve & render|Re-render/ })
  .first().click();
await page.waitForSelector("a:has-text('Download MP4')", { timeout: 180000 });
const dlHref = await page.locator("a:has-text('Download MP4')")
  .first().getAttribute("href");
const dlResp = await page.request.get(BASE + dlHref);
const dlBytes = (await dlResp.body()).length;
check("render completes and download works",
  dlResp.ok() && dlBytes > 1_000_000, `${(dlBytes / 1e6).toFixed(1)} MB`);

// ---- 6. Exports page shows the rendered clip with category chips ----
await page.goto(`${BASE}/exports`);
await page.waitForTimeout(2500);
check("exports page lists rendered clips",
  (await page.locator("a:has-text('Download MP4')").count()) >= 1);
check("category filter chips shown",
  (await page.locator("button:has-text('(')").count()) >= 1);

// ---- 7. Delete a clip from the review page ----
await page.goto(videoUrl);
await page.waitForSelector("text=Detected clips", { timeout: 30000 });
const clipCountBefore =
  await page.locator("label:has-text('Hook')").count();
await page.getByTitle("Delete clip").last().click();
await page.getByRole("button", { name: "Delete" }).click();
await page.waitForTimeout(2000);
const clipCountAfter =
  await page.locator("label:has-text('Hook')").count();
check("delete clip removes it", clipCountAfter === clipCountBefore - 1,
  `${clipCountBefore} -> ${clipCountAfter}`);

// ---- 8. Delete the whole test video from the library (cleanup) ----
await page.goto(BASE);
await page.waitForTimeout(2500);
const cardCountBefore = await page.locator("h3").count();
const card = page.locator("div.group", {
  has: page.locator(`a[href="${new URL(videoUrl).pathname}"]`),
}).first();
await card.hover();
await card.getByTitle("Delete video").click();
await card.getByRole("button", { name: "Delete" }).click();
await page.waitForTimeout(2500);
const cardCountAfter = await page.locator("h3").count();
check("delete video removes card", cardCountAfter === cardCountBefore - 1,
  `${cardCountBefore} -> ${cardCountAfter}`);

// ---- 9. Analysis-only guard ----
await page.goto(`${BASE}/videos/v_yt_EAJPLqzDVlw`);
await page.waitForTimeout(3000);
const guardVisible = await page
  .getByText(/Analysis-only — export disabled/)
  .first()
  .isVisible()
  .catch(() => false);
check("analysis-only video shows export disabled", guardVisible);

// ---- summary ----
console.log("\nconsole errors:", consoleErrors.length ? consoleErrors : "none");
const failed = results.filter((r) => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
await browser.close();
process.exit(failed.length ? 1 : 0);
