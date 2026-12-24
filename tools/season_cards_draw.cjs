/* Draw the season proposal cards for tools/season_cards.py, which holds the rules and calls this file.
 * stdin: {playwright, out, count, fit, plates: [{id, html}]}. stdout: {cards: [{id, font}], tooLong: [ids]}.
 * A plate that does not fit at 24 px or more gets no card. The browser is launched silent. */
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const {silentLaunch} = require('./silent_browser.cjs');

async function main() {
  const job = JSON.parse(fs.readFileSync(0, 'utf8'));
  const {chromium} = require(job.playwright);
  const browser = await silentLaunch(chromium, {headless: true});
  const cards = [], tooLong = [];
  try {
    const page = await browser.newPage({viewport: {width: 1080, height: 1350}});
    for (const plate of job.plates) {
      if (cards.length === job.count) break;
      await page.setContent(plate.html);
      const fit = await page.evaluate(`(${job.fit})()`);
      if (!fit.fits || fit.font < 24) { tooLong.push(plate.id); continue; }
      await page.locator('.plate').screenshot({path: path.join(job.out, `${plate.id}.png`)});
      cards.push({id: plate.id, font: fit.font});
    }
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify({cards, tooLong}));
}

main().catch(error => { process.stderr.write(`${error.name}: the cards could not be drawn\n`); process.exit(1); });
