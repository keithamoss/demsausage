import { configureStore } from '@reduxjs/toolkit';
import { afterEach, describe, expect, it, vi } from 'vitest';
import appReducer from '../../features/app/appSlice';
import { api } from './api';
import { isCardFileVersionPruned } from './cardFiles';
import { electionsApi } from './elections';
import { findNearbyFeatures } from './nearby';
import { pollingPlacesApi, toPointsFileError } from './pollingPlaces';
import type { PublishedPointFeature } from './publishedDataTypes';

vi.mock('@sentry/browser', () => ({ captureMessage: vi.fn() }));
// The tests run in Node, and `utils.ts` (through `api.ts`) reads `window` on import.
vi.hoisted(() => {
	globalThis.window ??= {} as Window & typeof globalThis;
});

interface NearbyVectors {
	cases: { name: string; lon: number; lat: number; results: { id: number; distance_km: number }[] }[];
	/** The election's booths, as `[id, lon, lat]`. */
	points: [number, number, number][];
}

// Django's own `polling_places/nearby/` results over the A21 synthetic fixture. Loaded by glob, as the
// election-open vectors are, so the typecheck doesn't need the file outside the package.
const vectorFiles = import.meta.glob<NearbyVectors>('../../../../shared/test-vectors/nearby.json', {
	import: 'default',
	eager: true,
});
const vectors = Object.values(vectorFiles)[0];

describe('findNearbyFeatures', () => {
	const features: PublishedPointFeature[] = (vectors?.points ?? []).map(([id, lon, lat]) => ({
		type: 'Feature',
		id,
		geometry: { type: 'Point', coordinates: [lon, lat] },
		properties: { noms: null, name: `Booth ${id}`, premises: '', state: 'NSW', ec_id: null, cf: '0' },
	}));

	it('loads the shared vectors', () => {
		expect(vectors?.cases.length).toBeGreaterThan(0);
	});

	// Django measures on the Earth's squashed shape and OpenLayers on a sphere, so distances can differ by up to
	// 0.5% (plus 0.01 km, as Django rounds to 2 places), and booths that close to each other can swap places.
	it.each(vectors?.cases ?? [])('finds the booths Django does: $name', ({ lon, lat, results }) => {
		const found = findNearbyFeatures(features, lon, lat);
		const djangoKm = new Map(results.map(({ id, distance_km }) => [id, distance_km]));

		expect(found.map(({ feature }) => feature.id).sort()).toEqual(results.map(({ id }) => id).sort());
		for (const [i, { distance_km }] of results.entries()) {
			const tolerance = distance_km * 0.005 + 0.01;
			expect(Math.abs(found[i].distanceKm - distance_km)).toBeLessThan(tolerance);
			expect(Math.abs((djangoKm.get(found[i].feature.id) ?? 0) - distance_km)).toBeLessThan(tolerance);
		}
	});

	it('orders booths at the same distance by id', () => {
		const booth = (id: number) => ({ ...features[0], id });
		expect(findNearbyFeatures([booth(3), booth(1), booth(2)], 145, -31).map(({ feature }) => feature.id)).toEqual([
			1, 2, 3,
		]);
	});
});

const fixtureFiles = import.meta.glob<string>('../../test-fixtures/data/**/*.json', {
	query: '?raw',
	import: 'default',
	eager: true,
});

/**
 * Stub fetch to serve the fixture files, failing any URL in `failing` with `status`.
 *
 * @param failing - URLs to fail.
 * @param status - The failing URLs' status.
 * @returns The fetch mock.
 */
function stubFixtureFetch(failing: string[] = [], status = 500) {
	const fetchMock = vi.fn(async (url: string) =>
		failing.includes(url) ? new Response('', { status }) : new Response(fixtureFiles[`../../test-fixtures${url}`]),
	);
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

/** A store with the fixture elections loaded, as the search page has. */
async function storeWithElections() {
	const store = configureStore({
		reducer: { app: appReducer, [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});
	await store.dispatch(electionsApi.endpoints.getElections.initiate());
	return store;
}

describe('getPollingPlaceByLatLonLookup', () => {
	afterEach(() => {
		vi.useRealTimers();
		vi.unstubAllGlobals();
	});

	it('returns the nearest booths with their cards, fetching the points file once', async () => {
		const fetchMock = stubFixtureFetch();
		const store = await storeWithElections();

		const search = (lon: number, lat: number) =>
			store.dispatch(pollingPlacesApi.endpoints.getPollingPlaceByLatLonLookup.initiate({ electionId: 901, lon, lat }));
		const { data } = await search(151.2093, -33.8688);
		// A second search reuses the loaded points file and card file.
		await search(151.18, -33.89);

		expect(data?.map((pollingPlace) => pollingPlace.id)).toEqual([5001, 5002, 5003, 5004, 5005]);
		expect(data?.[0]).toMatchObject({ name: 'Harbourview Public School', has_approved_subs: true });
		expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
			'/data/elections.json',
			'/data/901/v3-20270320093000/points.json',
			'/data/901/v3-20270320093000/cards/0.json',
		]);
	});

	it('fails the search if a card file fails', async () => {
		vi.useFakeTimers({ shouldAdvanceTime: true });
		stubFixtureFetch(['/data/901/v3-20270320093000/cards/1.json']);
		const store = await storeWithElections();

		// Dubbo: nothing within 50 km, so the fallback reaches booths in both card files.
		const request = store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByLatLonLookup.initiate({ electionId: 901, lon: 148.6, lat: -32.25 }),
		);
		await vi.runAllTimersAsync();
		const { error } = await request;

		expect(error).toMatchObject({ status: 'CUSTOM_ERROR', error: 'CARD_FILE_ERROR' });
		expect(isCardFileVersionPruned(error)).toBe(false);
	});

	it.each([
		['points file', '/data/901/v3-20270320093000/points.json'],
		['card file', '/data/901/v3-20270320093000/cards/0.json'],
	])('asks for a reload if the %s is gone', async (_name, url) => {
		stubFixtureFetch([url], 404);
		// Fresh modules, so the files loaded by the tests above aren't already cached.
		vi.resetModules();
		const { pollingPlacesApi: freshPollingPlacesApi } = await import('./pollingPlaces');
		const store = configureStore({
			reducer: { app: appReducer, [freshPollingPlacesApi.reducerPath]: freshPollingPlacesApi.reducer },
			middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(freshPollingPlacesApi.middleware),
		});
		const { electionsApi: freshElectionsApi } = await import('./elections');
		await store.dispatch(freshElectionsApi.endpoints.getElections.initiate());

		const { error } = await store.dispatch(
			freshPollingPlacesApi.endpoints.getPollingPlaceByLatLonLookup.initiate({
				electionId: 901,
				lon: 151.2093,
				lat: -33.8688,
			}),
		);

		expect(isCardFileVersionPruned(error)).toBe(true);
	});
});

describe('toPointsFileError', () => {
	it('asks for a reload for a missing points file, and leaves other errors as they are', () => {
		expect(isCardFileVersionPruned(toPointsFileError({ status: 404, data: '' }))).toBe(true);
		expect(toPointsFileError({ status: 500, data: '' })).toEqual({ status: 500, data: '' });
	});
});
