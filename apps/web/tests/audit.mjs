import { chromium } from "playwright";
const S = "/private/tmp/claude-501/-Users-laxmankc-startup-Content-Creation-Factory/94847f50-21b0-4608-bc21-baa066dae68a/scratchpad";
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1440, height: 900 } });
const shots = [
  ["http://localhost:3000/", "audit_library"],
  ["http://localhost:3000/new", "audit_new"],
  ["http://localhost:3000/videos/v_20260709_1d4feccb", "audit_review"],
  ["http://localhost:3000/videos/v_yt_EAJPLqzDVlw", "audit_processing"],
];
for (const [url, name] of shots) {
  await p.goto(url);
  await p.waitForTimeout(2500);
  await p.screenshot({ path: `${S}/${name}.png`, fullPage: name === "audit_review" });
}
await b.close();
console.log("done");
