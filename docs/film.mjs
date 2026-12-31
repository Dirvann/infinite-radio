// node docs/film.mjs <address> <folder>: makes the pictures and the film for the README, on a radio with empty data.
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
const { chromium } = createRequire((process.env.PLAYWRIGHT_FROM || process.cwd()) + "/")("playwright-core");
const [, , address, out] = process.argv;
mkdirSync(`${out}/frames`, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROME, args: ["--autoplay-policy=no-user-gesture-required"] });
const page = await browser.newPage({ viewport: { width: 1200, height: 860 } });
page.setDefaultTimeout(90000);
const wait = s => page.waitForTimeout(s * 1000), shot = name => page.screenshot({ path: `${out}/${name}.png` });
await page.goto(address);
await page.fill("#text", "sunny disco house, funky bass guitar, bright strings, 120 bpm"); await page.click("#textform [type=submit]");
await page.click("#play"); await page.waitForFunction(() => radio.current); await wait(8);
let filming = true; const times = [];
const film = (async () => { while (filming) { const began = Date.now(); await page.screenshot({ path: `${out}/frames/${String(times.length).padStart(4, "0")}.jpg`, type: "jpeg", quality: 92 }); times.push(began); await new Promise(r => setTimeout(r, Math.max(0, 125 - (Date.now() - began)))); } })();
const turned = async act => { const old = await page.evaluate(() => radio.state.version); await act(); await page.waitForFunction(v => radio.state.parts.find(p => p.id === radio.current)?.version > v, old); };
await wait(2);
await page.fill("#text", ""); await page.locator("#text").pressSequentially("slow jazz trio, brushed drums, upright bass, soft piano", { delay: 35 });
await turned(() => page.click("#textform [type=submit]")); await wait(3); await shot("page");
await page.click("#tab-chord"); await wait(1);
for (const n of [0, 1, 2]) { await page.locator("#p-rest .add, #p-move .add, #p-pull .add").nth(n * 2).click(); await wait(0.7); }
await wait(1); await shot("chords");
await turned(() => page.click("#chordform [type=submit]")); await wait(3);
filming = false; await film;
writeFileSync(`${out}/frames/list.txt`, times.map((t, i) => `file '${String(i).padStart(4, "0")}.jpg'\nduration ${(((times[i + 1] ?? t + 1500) - t) / 1000).toFixed(3)}`).join("\n"));
console.log(times.length, "pictures in", (times.at(-1) - times[0]) / 1000, "s");
await page.click("#tab-words"); await page.fill("#about", "the last train home after a long summer day");
await turned(() => page.click("#wordform [type=submit]")).then(() => wait(3), () => console.log("no lyrics in time")); await shot("lyrics");
await browser.close();
