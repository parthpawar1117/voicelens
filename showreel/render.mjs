// Renders the animation frame-by-frame using Playwright
// Usage: node render.mjs
import { chromium } from 'playwright';
import { writeFileSync, mkdirSync, existsSync } from 'fs';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

const __dir = dirname(fileURLToPath(import.meta.url));
const FRAMES_DIR = join(__dir, 'frames');
const FPS = 30;
const DUR = 15.0;
const TOTAL = Math.ceil(DUR * FPS);

if (!existsSync(FRAMES_DIR)) mkdirSync(FRAMES_DIR);

console.log(`Rendering ${TOTAL} frames at ${FPS}fps...`);

const browser = await chromium.launch({
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args: ['--disable-web-security', '--no-sandbox', '--disable-gpu']
});
const page = await browser.newPage();
await page.setViewportSize({ width: 1920, height: 1080 });

const htmlPath = 'file://' + join(__dir, 'index.html');
await page.goto(htmlPath, { waitUntil: 'networkidle' });
await page.waitForTimeout(500); // let fonts settle

// Disable autoplay
await page.evaluate(() => { window._renderMode = true; });

const BATCH = 6; // frames per batch call
let done = 0;

for (let batch = 0; batch * BATCH < TOTAL; batch++) {
  const startFrame = batch * BATCH;
  const endFrame = Math.min(startFrame + BATCH, TOTAL);

  // Render batch: seek each frame, grab JPEG
  const jpegs = await page.evaluate(async ([sf, ef, fps]) => {
    const results = [];
    for (let f = sf; f < ef; f++) {
      const t = f / fps;
      window.seek(t);
      const blob = await new Promise(r => document.getElementById('c').toBlob(r, 'image/jpeg', 0.92));
      const ab = await blob.arrayBuffer();
      results.push(Array.from(new Uint8Array(ab)));
    }
    return results;
  }, [startFrame, endFrame, FPS]);

  jpegs.forEach((bytes, i) => {
    const frameNum = startFrame + i;
    const padded = String(frameNum).padStart(5, '0');
    writeFileSync(join(FRAMES_DIR, `frame_${padded}.jpg`), Buffer.from(bytes));
  });

  done += jpegs.length;
  if (done % 30 === 0 || done === TOTAL) {
    process.stdout.write(`\r  ${done}/${TOTAL} frames (${Math.round(done/TOTAL*100)}%)`);
  }
}

console.log('\nFrames done.');
await browser.close();
