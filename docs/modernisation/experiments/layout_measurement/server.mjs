// HTTP/2 TLS server for the layout measurement (doc 15 §4.4).
// Usage: node server.mjs APP_BUILD_DIR LAYOUTS_DIR BOOTHS_JSON CERT_DIR [port]
// Each request picks its configuration from headers the runner sets on the browser context:
//   x-lm-layout: today|full|tiles|booth|chunks|bgall|bgview   x-lm-enc: identity|gz|br5|br11|live (gzip level 1, as the live site sends today)   x-lm-cap: 20|50
// App assets are always served br-11 (the same in every run). Data responses use x-lm-enc.
// The 'today' layout answers search/lookup/nearby from BOOTHS_JSON in today's serializer shapes,
// compressed on the fly, after a delay for today's server time. The delays were measured on the
// live site on 2026-12-03: each endpoint's TTFB minus the uncached map request's TTFB (which takes
// the same Cloudflare-to-origin trip with almost no Django work), medians of 10 requests.
const SERVER_MS = { lookup: 115, search: 135, nearby: 160, nearbyFallback: 265 };
import { readFileSync, existsSync, statSync } from 'node:fs';
import { createSecureServer } from 'node:http2';
import { join, extname, normalize } from 'node:path';
import { brotliCompressSync, gzipSync, constants as Z } from 'node:zlib';

const [appDir, layoutsDir, boothsPath, certDir, portArg] = process.argv.slice(2);
const port = Number(portArg ?? 8443);
const booths = JSON.parse(readFileSync(boothsPath, 'utf8'));
const byId = new Map(booths.map((b) => [b.id, b]));

const TYPES = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const appCache = new Map();
const appFile = (rel) => {
	if (appCache.has(rel)) return appCache.get(rel);
	const p = normalize(join(appDir, rel));
	if (!p.startsWith(appDir) || !existsSync(p) || !statSync(p).isFile()) return null;
	const raw = readFileSync(p);
	const text = /\.(js|css|html|json|svg)$/.test(p);
	const v = { raw, br: text ? brotliCompressSync(raw, { params: { [Z.BROTLI_PARAM_QUALITY]: 11 } }) : null, type: TYPES[extname(p)] ?? 'application/octet-stream' };
	appCache.set(rel, v);
	return v;
};

const encodeDynamic = (raw, enc) => {
	if (enc === 'gz' || enc === 'live') return [gzipSync(raw, { level: enc === 'gz' ? 6 : 1 }), 'gzip'];
	if (enc === 'br5' || enc === 'br11') return [brotliCompressSync(raw, { params: { [Z.BROTLI_PARAM_QUALITY]: enc === 'br5' ? 5 : 11 } }), 'br'];
	return [raw, null];
};

const DIRS = { bgall: 'chunks', bgview: 'chunks' };
const staticData = (layoutName, rel, enc) => {
	const layout = DIRS[layoutName] ?? layoutName;
	const p = normalize(join(layoutsDir, layout, rel));
	if (!p.startsWith(join(layoutsDir, layout)) || !existsSync(p)) return null;
	if (enc === 'identity') return [readFileSync(p), null];
	const suffix = enc === 'gz' ? '.gz' : `.${enc}`;
	return [readFileSync(p + suffix), enc === 'gz' || enc === 'live' ? 'gzip' : 'br'];
};

// today's PollingPlacesSerializer shape
const todayShape = (b, extra = {}) => ({
	id: b.id, name: b.name, geom: b.geom, facility_type: b.facility_type, booth_info: b.booth_info,
	wheelchair_access: b.wheelchair_access, wheelchair_access_description: b.wheelchair_access_description,
	entrance_desc: b.entrance_desc, opening_hours: b.opening_hours, premises: b.premises, address: b.address,
	divisions: b.divisions, state: b.state, chance_of_sausage: b.chance_of_sausage,
	stall: b.stall === null ? null : (({ source, ...s }) => s)(b.stall), ec_id: b.ec_id, extras: b.extras, ...extra,
});
const km = (lon1, lat1, lon2, lat2) => {
	const r = Math.PI / 180;
	const a = Math.sin(((lat2 - lat1) * r) / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(((lon2 - lon1) * r) / 2) ** 2;
	return 12742 * Math.asin(Math.sqrt(a));
};
let delay = 0;
const todayApi = (path, q) => {
	delay = 0;
	if (path === '/api/0.1/polling_places/search/') {
		const ids = q.getAll('ids').flatMap((v) => v.split(',')).map(Number);
		delay = SERVER_MS.search;
		return ids.map((i) => byId.get(i)).filter(Boolean).map((b) => todayShape(b));
	}
	if (path === '/api/0.1/polling_places/lookup/') {
		// find_by_lookup_terms: '_' becomes ' ', case-insensitive, premises optional
		const n = (s) => s.replace(/_/g, ' ').toLowerCase();
		delay = SERVER_MS.lookup;
		const m = booths.filter((b) => n(b.name) === n(q.get('name')) && n(b.state) === n(q.get('state')) && (!q.has('premises') || n(b.premises) === n(q.get('premises'))));
		return m.length === 1 ? todayShape(m[0], { has_approved_subs: m[0].has_approved_subs }) : undefined;
	}
	if (path === '/api/0.1/polling_places/nearby/') {
		const [lon, lat] = q.get('lonlat').split(',').map(Number);
		const d = booths.map((b) => [b, km(lon, lat, b.lon, b.lat)]).sort((a, b) => a[1] - b[1]);
		let hits = d.filter((x) => x[1] <= 50).slice(0, 15);
		delay = SERVER_MS.nearby;
		if (hits.length === 0) {
			hits = d.filter((x) => x[1] <= 1000).slice(0, 15);
			delay = SERVER_MS.nearbyFallback;
		}
		return hits.map(([b, k]) => todayShape(b, { distance_km: Math.round(k * 100) / 100 }));
	}
	return undefined;
};

const server = createSecureServer({ key: readFileSync(join(certDir, 'key.pem')), cert: readFileSync(join(certDir, 'cert.pem')), allowHTTP1: false });
server.on('stream', (stream, headers) => {
	const layout = headers['x-lm-layout'] ?? 'today';
	const enc = headers['x-lm-enc'] ?? 'br11';
	const cap = Number(headers['x-lm-cap'] ?? 20);
	const url = new URL(headers[':path'], 'https://x');
	const path = url.pathname;
	const send = (status, body, type, encoding, extra = {}) => {
		const h = { ':status': status, 'content-type': type, 'cache-control': 'no-store', ...extra };
		if (encoding) h['content-encoding'] = encoding;
		stream.respond(h);
		stream.end(body);
	};

	if (path.startsWith('/api/') || path.startsWith('/data/')) {
		const rel = path.startsWith('/api/') ? join(path, 'index.json') : path;
		const s = staticData(layout, rel, enc);
		if (s) return send(200, s[0], 'application/json', s[1]);
		if (layout === 'today') {
			const obj = todayApi(path, url.searchParams);
			if (obj !== undefined) {
				const [body, e] = encodeDynamic(Buffer.from(JSON.stringify(obj)), enc);
				return void setTimeout(() => send(200, body, 'application/json', e), delay);
			}
		}
		return send(404, '{}', 'application/json');
	}

	const f = appFile(path === '/' ? 'index.html' : path.slice(1));
	if (f && !path.endsWith('.html') && path !== '/') return send(200, f.br ?? f.raw, f.type, f.br ? 'br' : null);
	// SPA routes: index.html with the run's configuration injected
	const cfg = { layout, cap, pointsUrl: layout === 'today' ? undefined : '/data/58/points.json' };
	const html = appFile('index.html').raw.toString().replace('<head>', `<head><script>window.__LM=${JSON.stringify(cfg)}</script>`);
	const [body, e] = encodeDynamic(Buffer.from(html), 'br11');
	send(200, body, 'text/html', e);
});
server.listen(port, () => console.log(`listening https://localhost:${port}`));
