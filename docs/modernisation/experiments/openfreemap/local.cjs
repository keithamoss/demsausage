const { chromium } = require('playwright');
const VIEWS = { sydney_cbd: '@-33.86880,151.2093,z15', greater_sydney: '@-33.87000,151.0500,z10', dubbo: '@-32.25690,148.6011,z13', nsw: '@-32.50000,147.0000,z6', australia: '@-27.00000,134.0000,z4' };
(async () => {
  const b = await chromium.launch();
  for (const [vp, size] of [['mobile', { width: 412, height: 823 }], ['desktop', { width: 1280, height: 800 }]]) {
    for (const [name, view] of Object.entries(VIEWS)) {
      const ctx = await b.newContext({ ignoreHTTPSErrors: true, viewport: size, deviceScaleFactor: 2, extraHTTPHeaders: { 'x-lm-layout': 'bgview' } });
      await ctx.route((u) => !(u.href.startsWith('https://localhost:8444') || u.hostname === 'tiles.openfreemap.org'), (r) => r.abort());
      const p = await ctx.newPage();
      p.on('pageerror', (e) => console.log('pageerror', String(e).slice(0, 200)));
      await p.goto(`https://localhost:8444/federal_election_2025/m/${view}/`);
      await p.waitForFunction(() => window.__lm_points !== undefined, null, { timeout: 60000 });
      await p.waitForLoadState('networkidle').catch(() => {});
      await p.waitForTimeout(3000);
      await p.screenshot({ path: `../ofm/local/${name}_${vp}.png` });
      console.log(name, vp);
      await ctx.close();
    }
  }
  await b.close();
})();
