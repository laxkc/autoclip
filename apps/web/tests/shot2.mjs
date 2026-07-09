import { chromium } from "playwright";
const S = "/private/tmp/claude-501/-Users-laxmankc-startup-Content-Creation-Factory/94847f50-21b0-4608-bc21-baa066dae68a/scratchpad";
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
for (const [url, name, wait] of [
  ["http://localhost:3000/", "v2_library", 4000],
  ["http://localhost:3000/new", "v2_new", 1500],
  ["http://localhost:3000/exports", "v2_exports", 3000],
  ["http://localhost:3000/videos/v_20260709_1d4feccb", "v2_review", 4000],
]) {
  await p.goto(url);
  await p.waitForTimeout(wait);
  await p.screenshot({ path: `${S}/${name}.png` });
}
await b.close();
console.log("done");
