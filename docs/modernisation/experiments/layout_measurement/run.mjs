// Playwright runner for the layout measurement (doc 15 §4.4).
// Usage: [START=n] [PORT=8443] [ALLOW=host,host] [BASEMAP=1] node run.mjs OUT.jsonl RUNS [matrix] [layouts,comma,separated]
//   server.mjs must be listening on PORT (default 8443). ALLOW lets those extra hosts through the block
//   (e.g. tiles.openfreemap.org for the OpenFreeMap build, doc 15 §4.6). BASEMAP=1 also records
//   rec.basemap: the first OpenLayers 'rendercomplete' after the base layer's source is ready and has loaded tiles.
// matrix: 'main' (every layout x scenario), 'enc' (first map under several encodings) or 'first' (first map per layout).
// Each run: fresh browser context, Lighthouse-like throttling, third-party hosts blocked.
import { appendFileSync } from 'node:fs';
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright'); // require() finds the pre-installed copy

const [out, runsArg, matrix = 'main', layoutsArg] = process.argv.slice(2);
const RUNS = Number(runsArg ?? 15);
const BASE = `https://localhost:${process.env.PORT ?? 8443}`;
const ALLOW = (process.env.ALLOW ?? '').split(',').filter(Boolean).map((h) => `https://${h}/`);
const ELECTION = 'federal_election_2025';
const THROTTLE = { offline: false, latency: 562.5, downloadThroughput: (1475 * 1024) / 8, uploadThroughput: (675 * 1024) / 8 };
const CPU = 4;

const SCENARIOS = {
	single: { view: '@-33.8700,151.2000,z15', pick: { exactly: 1 }, cap: 20 },
	city20: { view: '@-33.8700,151.0500,z10', pick: { atLeast: 20 }, cap: 20 },
	wide20: { view: '@-33.0000,147.0000,z6', pick: { atLeast: 20 }, cap: 20 },
	wide50: { view: '@-33.0000,147.0000,z6', pick: { atLeast: 50 }, cap: 50 },
	rural: { view: '@-26.0000,141.0000,z7', nearby: [141.0, -26.0], cap: 20 },
};
const LAYOUTS = layoutsArg ? layoutsArg.split(',') : ['today', 'full', 'tiles', 'booth', 'chunks'];

const configs = [];
// 'today' is served as the live site serves it (gzip level 1); the static layouts as precompressed br-11.
if (matrix === 'main') {
	for (const layout of LAYOUTS) for (const scenario of Object.keys(SCENARIOS)) configs.push({ layout, scenario, enc: layout === 'today' ? 'live' : 'br11' });
} else if (matrix === 'first') {
	for (const layout of LAYOUTS) configs.push({ layout, scenario: 'firstmap', enc: layout === 'today' ? 'live' : 'br11' });
} else {
	for (const enc of ['live', 'gz', 'br11']) configs.push({ layout: 'today', scenario: 'firstmap', enc });
	for (const layout of ['full', 'chunks']) for (const enc of ['gz', 'br5', 'br11']) configs.push({ layout, scenario: 'firstmap', enc });
}

const shuffle = (a, seed) => {
	const r = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31);
	for (let i = a.length - 1; i > 0; i--) {
		const j = Math.floor(r() * (i + 1));
		[a[i], a[j]] = [a[j], a[i]];
	}
	return a;
};

const browser = await chromium.launch();

async function runOne({ layout, scenario, enc }, run) {
	const sc = SCENARIOS[scenario] ?? { view: '@-33.8700,151.2000,z11' };
	const ctx = await browser.newContext({
		ignoreHTTPSErrors: true,
		viewport: { width: 412, height: 823 },
		extraHTTPHeaders: { 'x-lm-layout': layout, 'x-lm-enc': enc, 'x-lm-cap': String(sc.cap ?? 20) },
	});
	await ctx.route((url) => !url.href.startsWith(BASE) && !ALLOW.some((a) => url.href.startsWith(a)), (r) => r.abort());
	await ctx.addInitScript(() => {
		const t = setInterval(() => {
			const map = window.__lm_map;
			if (!map) return;
			clearInterval(t);
			let loaded = 0;
			let hooked = null;
			map.on('rendercomplete', () => {
				const base = map.getLayers().item(0);
				const src = base && !base.get('isSausageLayer') ? base.getSource() : null;
				if (src && src !== hooked) {
					hooked = src;
					src.on('tileloadend', () => { loaded += 1; });
				}
				if (window.__lm_basemap === undefined && src && src.getState() === 'ready' && loaded > 0) window.__lm_basemap = performance.now();
			});
			map.on('postrender', () => {
				const base = map.getLayers().item(0);
				const src = base && !base.get('isSausageLayer') ? base.getSource() : null;
				if (src && src !== hooked) {
					hooked = src;
					src.on('tileloadend', () => { loaded += 1; });
				}
			});
		}, 5);
	});
	const page = await ctx.newPage();
	const cdp = await ctx.newCDPSession(page);
	await cdp.send('Network.enable');
	await cdp.send('Network.setCacheDisabled', { cacheDisabled: false });
	await cdp.send('Network.emulateNetworkConditions', THROTTLE);
	await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });

	const reqs = new Map();
	const bytes = { pre: 0, post: 0, preData: 0, postData: 0, postFiles: 0 };
	let phase = 'pre';
	cdp.on('Network.requestWillBeSent', (e) => reqs.set(e.requestId, e.request.url));
	cdp.on('Network.loadingFinished', (e) => {
		const url = reqs.get(e.requestId) ?? '';
		const data = url.includes('/api/') || url.includes('/data/');
		bytes[phase] += e.encodedDataLength;
		if (data) bytes[`${phase}Data`] += e.encodedDataLength;
		if (data && phase === 'post') bytes.postFiles += 1;
	});

	const rec = { layout, scenario, enc, run };
	try {
		await page.goto(`${BASE}/${ELECTION}/m/${sc.view}/`, { waitUntil: 'commit', timeout: 120000 });
		await page.waitForFunction(() => window.__lm_points !== undefined, null, { timeout: 120000, polling: 50 });
		rec.firstMap = await page.evaluate(() => window.__lm_points);
		if (process.env.BASEMAP) {
			await page.waitForFunction(() => window.__lm_basemap !== undefined, null, { timeout: 120000, polling: 50 });
			rec.basemap = await page.evaluate(() => window.__lm_basemap);
		}

		if (scenario !== 'firstmap') {
			await page.waitForTimeout(1500); // let onMapLoaded and rendering settle
			await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
			let target;
			if (sc.pick) {
				target = await page.evaluate((pick) => {
					const map = window.__lm_map;
					const layer = map.getLayers().getArray().find((l) => l.get('isSausageLayer'));
					const size = map.getSize();
					const opts = { hitTolerance: 5, layerFilter: (l) => l.get('isSausageLayer') === true };
					const feats = layer.getSource().getFeatures().slice().sort((a, b) => a.getId() - b.getId());
					for (const f of feats) {
						const px = map.getPixelFromCoordinate(f.getGeometry().getCoordinates()).map(Math.round);
						if (px[0] < 20 || px[1] < 120 || px[0] > size[0] - 20 || px[1] > size[1] - 120) continue;
						let n = 0;
						map.forEachFeatureAtPixel(px, () => { n += 1; }, opts);
						if ((pick.exactly && n === pick.exactly) || (pick.atLeast && n >= pick.atLeast)) return { px, n };
					}
					return null;
				}, sc.pick);
				if (!target) throw new Error('no click target');
				rec.hits = target.n;
			}
			const box = await page.locator('.ol-viewport').first().boundingBox();
			await cdp.send('Emulation.setCPUThrottlingRate', { rate: CPU });
			phase = 'post';
			if (sc.pick) {
				await page.mouse.click(box.x + target.px[0], box.y + target.px[1]);
				await page.waitForFunction(() => window.__lm_click !== undefined && window.__lm_done !== undefined && window.__lm_done > window.__lm_click, null, { timeout: 120000, polling: 20 });
				rec.action = await page.evaluate(() => window.__lm_done - window.__lm_click);
				Object.assign(rec, await page.evaluate(() => ({ bgAfterClick: window.__lm_bg === undefined ? null : window.__lm_bg - window.__lm_click, bgFiles: window.__lm_bg_files })));
			} else {
				const [lon, lat] = sc.nearby;
				await page.evaluate(({ e, lon, lat, view }) => {
					window.__lm_click = performance.now();
					history.pushState({}, '', `/${e}/search/gps/${lon},${lat}/m/${view}/`);
					dispatchEvent(new PopStateEvent('popstate'));
				}, { e: ELECTION, lon, lat, view: sc.view });
				await page.waitForFunction(() => window.__lm_done !== undefined && window.__lm_done > window.__lm_click, null, { timeout: 120000, polling: 20 });
				rec.action = await page.evaluate(() => window.__lm_done - window.__lm_click);
				Object.assign(rec, await page.evaluate(() => ({ bgAfterClick: window.__lm_bg === undefined ? null : window.__lm_bg - window.__lm_click, bgFiles: window.__lm_bg_files })));
			}
			await page.waitForTimeout(300);
		}
	} catch (e) {
		rec.error = String(e).slice(0, 300);
	}
	Object.assign(rec, bytes);
	await ctx.close();
	appendFileSync(out, `${JSON.stringify(rec)}\n`);
	console.log(JSON.stringify(rec));
}

for (let run = Number(process.env.START ?? 0); run < RUNS; run++) {
	for (const c of shuffle([...configs], run + 1)) await runOne(c, run);
}
await browser.close();
