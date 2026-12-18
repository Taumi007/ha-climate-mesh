// Screenshots of the panel with the mock hass of index.html.
// Serve the repository root first:  python3 -m http.server 8765 --bind 127.0.0.1
// then:  node tests/ui/shot.js [out-dir]   (Playwright, Chromium)
const { chromium, devices } = require("playwright");

const BASE = "http://127.0.0.1:8765/tests/ui/index.html";
const out = process.argv[2] ?? ".";

async function open(browser, options, query = "") {
  const page = await browser.newPage(options);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.stack));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  await page.goto(BASE + query);
  await page.waitForTimeout(800);
  return { page, errors };
}

(async () => {
  const browser = await chromium.launch();
  for (const width of [1400, 1600]) {
    const { page, errors } = await open(browser, { viewport: { width, height: 1000 } });
    await page.screenshot({ path: `${out}/rooms-${width}.png` });
    await page.evaluate(() => panel.setView("settings"));
    await page.waitForTimeout(800); // settings load first
    await page.evaluate(() => panel.settings.go("heat_load", { kind: "house" }));
    await page.waitForTimeout(1200);
    await page.locator("section.st-card", { hasText: "Übersicht" }).first().screenshot({ path: `${out}/overview-${width}.png` });
    await page.evaluate(() => panel.settings.go("rooms", { kind: "room", id: "wohnen", tab: "heat" }));
    await page.waitForTimeout(1200);
    await page.screenshot({ path: `${out}/heat-load-room-${width}.png`, fullPage: true });
    console.log(width, "errors:", errors);
    await page.close();
  }
  const { page, errors } = await open(browser, { ...devices["iPhone 14"] }, "?narrow");
  await page.screenshot({ path: `${out}/iphone.png` });
  console.log("iphone errors:", errors);
  await browser.close();
})();
