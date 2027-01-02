import { configureStore } from '@reduxjs/toolkit';
import { afterEach, describe, expect, it, vi } from 'vitest';
import appReducer from '../../features/app/appSlice';
import { api } from './api';
import { CARD_FILE_ERROR, isCardFileVersionPruned } from './cardFiles';
import { electionsApi } from './elections';
import { pollingPlacesApi } from './pollingPlaces';

vi.mock('@sentry/browser', () => ({ captureMessage: vi.fn() }));

// `api.ts` imports `utils.ts`, which reads `window` on load. The tests run in Node.
vi.hoisted(() => {
	vi.stubGlobal('window', {});
});

// The fixture folder mirrors the published keys, so `/data/elections.json` is `test-fixtures/data/elections.json`.
const fixtureFiles = import.meta.glob<string>('../../test-fixtures/data/**/*.json', {
	query: '?raw',
	import: 'default',
	eager: true,
});
const fixturesByURL = new Map(
	Object.entries(fixtureFiles).map(([path, text]) => [path.replace('../../test-fixtures', ''), text]),
);

// The card loader caches by URL for the life of the page, so a test that fails its card files gets a
// card folder of its own.
let testNumber = 0;

/**
 * Serve the fixture election's files, optionally with a fresh card folder that answers with `cardStatus`.
 *
 * @param cardStatus - If set, card files are served from a new folder and answer with this status.
 * @returns The fetch mock.
 */
function stubFetch(cardStatus?: number) {
	const cardsFolder = `/data/901/v3-20270320093000/cards-test-${++testNumber}/`;
	const fetchMock = vi.fn(async (url: string) => {
		if (cardStatus !== undefined && url.startsWith(cardsFolder)) {
			return new Response('', { status: cardStatus });
		}

		const text = fixturesByURL.get(url);
		if (text === undefined) {
			return new Response('Not found', { status: 404 });
		}
		if (cardStatus !== undefined && url === '/data/elections.json') {
			return new Response(text.replace('/data/901/v3-20270320093000/cards/', cardsFolder));
		}
		return new Response(text);
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

/**
 * Make a store with the elections list loaded, as the site has before any lookup runs.
 *
 * @returns The store.
 */
async function makeStore() {
	const store = configureStore({
		reducer: { app: appReducer, [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});
	await store.dispatch(electionsApi.endpoints.getElections.initiate());
	return store;
}

describe('booth lookups on the fixture election', () => {
	afterEach(() => {
		vi.useRealTimers();
		vi.unstubAllGlobals();
	});

	it('resolves a polling-place permalink to its card', async () => {
		stubFetch();
		const store = await makeStore();
		const { data } = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByUniqueDetailsLookup.initiate({
				electionId: 901,
				name: 'Seaside_Surf_Club',
				premises: 'Clubhouse',
				state: 'NSW',
			}),
		);
		expect(data?.id).toBe(5006);
		expect(data?.name).toBe('Seaside Surf Club');
		expect(data?.address).not.toBe('');
	});

	it('gives a 404 for a permalink that matches no booth', async () => {
		stubFetch();
		const store = await makeStore();
		const { error } = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByUniqueDetailsLookup.initiate({
				electionId: 901,
				name: 'Wattle_Creek_Public_School',
				premises: undefined,
				state: 'NSW',
			}),
		);
		expect(error).toEqual({ status: 404, data: 'Not found' });
	});

	it('resolves a by-ids search across card files', async () => {
		stubFetch();
		const store = await makeStore();
		const { data } = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByIdsLookup.initiate({
				electionId: 901,
				pollingPlaceIds: [5007, 5001, 999],
			}),
		);
		expect(data?.map((p) => [p.id, p.name])).toEqual([
			[5001, 'Harbourview Public School'],
			[5007, 'Border Hill Hall'],
		]);
	});

	it.each([
		['7006', { data: expect.objectContaining({ name: 'Seaside Surf Club', premises: 'Clubhouse', state: 'NSW' }) }],
		['999', { error: { status: 404, data: 'Not found' } }],
		['not-a-number', { error: { status: 404, data: 'Not found' } }],
	])('finds the booth of stall %s', async (stallId, expected) => {
		stubFetch();
		const store = await makeStore();
		const result = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByStallIdLookup.initiate({ electionId: 901, stallId }),
		);
		expect(result).toMatchObject(expected);
	});

	it('gives the reload error when the version folder has been pruned', async () => {
		stubFetch(404);
		const store = await makeStore();
		const { error } = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByIdsLookup.initiate({ electionId: 901, pollingPlaceIds: [5001] }),
		);
		expect(isCardFileVersionPruned(error)).toBe(true);
	});

	it('gives the reload error when the points file has been pruned', async () => {
		// The tab's `elections.json` names a points file it hasn't loaded yet, from a version since pruned.
		const elections = fixturesByURL
			.get('/data/elections.json')
			?.replace('v3-20270320093000/points', 'v2-20270310093000/points');
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) =>
				url === '/data/elections.json' ? new Response(elections) : new Response('', { status: 404 }),
			),
		);
		const store = await makeStore();
		const { error } = await store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByIdsLookup.initiate({ electionId: 901, pollingPlaceIds: [5001] }),
		);
		expect(isCardFileVersionPruned(error)).toBe(true);
	});

	it('gives the Try again error when a card file keeps failing', async () => {
		stubFetch(500);
		const store = await makeStore();
		vi.useFakeTimers();
		const request = store.dispatch(
			pollingPlacesApi.endpoints.getPollingPlaceByUniqueDetailsLookup.initiate({
				electionId: 901,
				name: 'Seaside_Surf_Club',
				premises: undefined,
				state: 'NSW',
			}),
		);
		await vi.runAllTimersAsync();
		const { error } = await request;
		expect(error).toMatchObject({ status: 'CUSTOM_ERROR', error: CARD_FILE_ERROR });
		expect(isCardFileVersionPruned(error)).toBe(false);
	});
});
