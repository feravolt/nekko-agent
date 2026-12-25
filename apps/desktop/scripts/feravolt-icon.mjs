// Regenerate the committed Windows icon after changing the fork's mark.
import { readFileSync, writeFileSync } from 'node:fs';
import { chromium } from 'playwright-core';

const svg = readFileSync(new URL('../../../docs/brand/feravolt.svg', import.meta.url), 'utf8');
const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : { channel: 'msedge' });
try {
  const page = await browser.newPage();
  const sizes = [16, 24, 32, 48, 64, 128, 256];
  const entries = Buffer.alloc(6 + 16 * sizes.length);
  entries.writeUInt16LE(1, 2);
  entries.writeUInt16LE(sizes.length, 4);
  const images = [entries];
  let offset = entries.length;
  for (const [index, size] of sizes.entries()) {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent('<style>body{margin:0} svg{display:block;width:100vw;height:100vh}</style>' + svg);
    const png = await page.screenshot({ omitBackground: true });
    const at = 6 + index * 16;
    entries[at] = entries[at + 1] = size % 256;
    entries.writeUInt16LE(1, at + 4);
    entries.writeUInt16LE(32, at + 6);
    entries.writeUInt32LE(png.length, at + 8);
    entries.writeUInt32LE(offset, at + 12);
    images.push(png);
    offset += png.length;
  }
  writeFileSync(new URL('../build/feravolt.ico', import.meta.url), Buffer.concat(images));
} finally {
  await browser.close();
}
