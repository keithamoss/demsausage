const { chromium } = require('playwright');
const VIEWS = { sydney_cbd: '@-33.86880,151.2093,z15', greater_sydney: '@-33.87000,151.0500,z10', dubbo: '@-32.25690,148.6011,z13', nsw: '@-32.50000,147.0000,z6', australia: '@-27.00000,134.0000,z4' };
(async () => {
  const b = await chromium.launch();
  const out = {};
  for (const [vp, size] of [['mobile', { width: 412, height: 823 }], ['desktop', { width: 1280, height: 800 }]]) {
    for (const [name, view] of Object.entries(VIEWS)) {
      const ctx = await b.newContext({ viewport: size, deviceScaleFactor: 2 });
      await ctx.route(/google-analytics|googletagmanager|sentry|doubleclick/, (r) => r.abort());
      const p = await ctx.newPage();
      let tileBytes = 0, tiles = 0;
      const methods = new Set();
      p.on('request', (r) => methods.add(r.method()));
      p.on('response', async (r) => { if (r.url().includes('api.mapbox.com/styles')) { tiles++; try { const h = await r.headerValue('content-length'); tileBytes += h ? Number(h) : (await r.body()).length; } catch {} } });
      await p.goto(`https://democracysausage.org/federal_election_2025/m/${view}/`, { waitUntil: 'networkidle', timeout: 90000 }).catch(() => {});
      await p.waitForTimeout(4000);
      await p.screenshot({ path: `live/${name}_${vp}.png` });
      out[`${name}_${vp}`] = { tiles, tileKB: Math.round(tileBytes / 1024), methods: [...methods] };
      console.log(name, vp, JSON.stringify(out[`${name}_${vp}`]));
      await ctx.close();
    }
  }
  require('fs').writeFileSync('live/tiles.json', JSON.stringify(out, null, 1));
  await b.close();
})();
