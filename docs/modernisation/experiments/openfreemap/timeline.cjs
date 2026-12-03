const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ ignoreHTTPSErrors: true, viewport: { width: 412, height: 823 }, extraHTTPHeaders: { 'x-lm-layout': 'bgview', 'x-lm-enc': 'br11', 'x-lm-cap': '20' } });
  await ctx.route(u => !u.href.startsWith('https://localhost:8444') && !u.href.startsWith('https://tiles.openfreemap.org/'), r => r.abort());
  const p = await ctx.newPage(); const c = await ctx.newCDPSession(p);
  await c.send('Network.enable');
  await c.send('Network.emulateNetworkConditions', { offline: false, latency: 562.5, downloadThroughput: 1475*1024/8, uploadThroughput: 675*1024/8 });
  await c.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const R = new Map(); let t0;
  c.on('Network.requestWillBeSent', e => { if (t0 === undefined) t0 = e.timestamp; R.set(e.requestId, { url: e.request.url, s: e.timestamp }); });
  c.on('Network.loadingFinished', e => { const r = R.get(e.requestId); if (r) { r.e = e.timestamp; r.b = e.encodedDataLength; } });
  await p.goto('https://localhost:8444/federal_election_2025/m/@-33.8700,151.2000,z11/', { waitUntil: 'commit' });
  await p.waitForFunction(() => window.__lm_points !== undefined, null, { timeout: 120000 });
  await p.waitForTimeout(8000);
  for (const r of R.values()) console.log(((r.s - t0)*1000).toFixed(0).padStart(6), (((r.e ?? NaN) - t0)*1000).toFixed(0).padStart(6), String(Math.round((r.b??0)/1024)).padStart(5)+'KB', r.url.replace(/\?.*/, '').slice(0, 90));
  await b.close();
})();
