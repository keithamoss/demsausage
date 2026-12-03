// Measurement overlay (doc 15 §4.4): answers the polling place queries from the static
// points file and card files instead of the API. Copied into src/app/services/ by apply.mjs.
// Not production code.
import { containsCoordinate } from 'ol/extent';
import { toLonLat } from 'ol/proj';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';

interface LMConfig {
	layout: 'today' | 'full' | 'tiles' | 'booth' | 'chunks' | 'bgall' | 'bgview';
	cap: number;
	pointsUrl?: string;
}

declare global {
	interface Window {
		__LM?: LMConfig;
		// biome-ignore lint/suspicious/noExplicitAny: measurement hook
		__lm_map?: any;
		__lm_points?: number;
		__lm_click?: number;
		__lm_done?: number;
		__lm_files?: number;
		__lm_bg?: number;
		__lm_bg_files?: number;
	}
}

export const lmLayout = () => window.__LM?.layout ?? 'today';
export const lmIsStatic = () => lmLayout() !== 'today';
export const lmCap = () => window.__LM?.cap ?? 20;
export const lmMarkDone = () => {
	window.__lm_done = performance.now();
};

// biome-ignore lint/suspicious/noExplicitAny: GeoJSON feature from the store
type F = any;

const files = new Map<string, Promise<F>>();
const fetchJSON = (url: string) => {
	let p = files.get(url);
	if (p === undefined) {
		window.__lm_files = (window.__lm_files ?? 0) + 1;
		p = fetch(url).then((r) => {
			if (!r.ok) throw new Error(`${r.status} ${url}`);
			return r.json();
		});
		files.set(url, p);
	}
	return p;
};

// biome-ignore lint/suspicious/noExplicitAny: RTK getState
const getFeatures = async (getState: () => any): Promise<F[]> => {
	for (;;) {
		const fc = getState().app.pollingPlaces;
		if (fc !== undefined) return fc.features;
		await new Promise((r) => setTimeout(r, 25));
	}
};

// Background loading (bgall / bgview): started once the map's points are ready.
const bgCards = new Map<number, IPollingPlace>();
// biome-ignore lint/suspicious/noExplicitAny: OpenLayers map and features
export const lmStartBackground = (electionId: number, map: any, features: any[]) => {
	const done = (n: number) => {
		window.__lm_bg = performance.now();
		window.__lm_bg_files = n;
	};
	if (lmLayout() === 'bgall') {
		fetchJSON(`/data/${electionId}/cards/all.json`).then((all) => {
			for (const [k, v] of Object.entries(all)) bgCards.set(Number(k), v as IPollingPlace);
			done(1);
		});
	} else if (lmLayout() === 'bgview') {
		const extent = map.getView().calculateExtent(map.getSize());
		const keys = [
			...new Set(
				features.filter((f) => containsCoordinate(extent, f.getGeometry().getCoordinates())).map((f) => f.get('cf') as string),
			),
		];
		Promise.all(keys.map((k) => fetchJSON(`/data/${electionId}/cards/${k}.json`))).then(() => done(keys.length));
	}
};

const cardsFor = async (electionId: number, features: F[]): Promise<IPollingPlace[]> => {
	if (lmLayout() === 'full') {
		return features.map((f) => f.properties.card);
	}
	if (lmLayout() === 'bgall' && features.every((f) => bgCards.has(f.id))) {
		return features.map((f) => bgCards.get(f.id) as IPollingPlace);
	}
	// Otherwise fetch the chunk files (bgview's background requests are shared through fetchJSON's cache)
	const keys = [...new Set(features.map((f) => f.properties.cf as string))];
	const loaded = new Map<string, F>();
	await Promise.all(
		keys.map(async (k) => loaded.set(k, await fetchJSON(`/data/${electionId}/cards/${k}.json`))),
	);
	return features.map((f) => {
		const file = loaded.get(f.properties.cf);
		return lmLayout() === 'booth' ? file : file[String(f.id)];
	});
};

const wrap = async <T>(fn: () => Promise<T>) => {
	try {
		return { data: await fn() };
	} catch (e) {
		return { error: { status: 'CUSTOM_ERROR', error: String(e) } as const };
	}
};

// biome-ignore lint/suspicious/noExplicitAny: RTK getState
export const lmByIds = (electionId: number, ids: number[], getState: () => any) =>
	wrap(async () => {
		const want = new Set(ids);
		const feats = (await getFeatures(getState)).filter((f) => want.has(f.id));
		return cardsFor(electionId, feats);
	});

export const lmLookup = (
	electionId: number,
	name: string,
	premises: string | undefined,
	state: string,
	// biome-ignore lint/suspicious/noExplicitAny: RTK getState
	getState: () => any,
) =>
	wrap(async () => {
		// Same matching as Django's find_by_lookup_terms: '_' becomes ' ', case-insensitive, premises optional
		const n = (s: string) => s.replace(/_/g, ' ').toLowerCase();
		const matches = (await getFeatures(getState)).filter(
			(f) =>
				n(f.properties.name) === n(name) &&
				n(f.properties.state) === n(state) &&
				(premises === undefined || n(f.properties.premises) === n(premises)),
		);
		if (matches.length !== 1) throw new Error('not found');
		const f = matches[0];
		return (await cardsFor(electionId, [f]))[0];
	});

const km = (lon1: number, lat1: number, lon2: number, lat2: number) => {
	const r = Math.PI / 180;
	const a =
		Math.sin(((lat2 - lat1) * r) / 2) ** 2 +
		Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(((lon2 - lon1) * r) / 2) ** 2;
	return 12742 * Math.asin(Math.sqrt(a));
};

// biome-ignore lint/suspicious/noExplicitAny: RTK getState
export const lmNearby = (electionId: number, lon: number, lat: number, getState: () => any) =>
	wrap(async () => {
		const withDist = (await getFeatures(getState)).map((f) => {
			const [flon, flat] = toLonLat(f.geometry.coordinates);
			return { f, d: km(lon, lat, flon, flat) };
		});
		withDist.sort((a, b) => a.d - b.d);
		let hits = withDist.filter((x) => x.d <= 50).slice(0, 15);
		if (hits.length === 0) hits = withDist.filter((x) => x.d <= 1000).slice(0, 15);
		const cards = await cardsFor(
			electionId,
			hits.map((x) => x.f),
		);
		return cards.map((c, i) => ({ ...c, distance_km: Math.round(hits[i].d * 100) / 100 }));
	});
