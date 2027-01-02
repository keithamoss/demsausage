import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	ELECTIONS_FILE_URL,
	UPCOMING_ELECTIONS_FILE_URL,
	fetchPublishedJSON,
	getCardFileURL,
	loadPointsFile,
} from './publishedData';
import type {
	PublishedCard,
	PublishedCardFile,
	PublishedCardStall,
	PublishedElection,
	PublishedElectionsFile,
	PublishedPointFeature,
	PublishedPointsFile,
	PublishedStallsFile,
	PublishedUpcomingElection,
	PublishedUpcomingElectionsFile,
} from './publishedDataTypes';

// Each type's keys, checked against the files at run time. `satisfies` makes a type change fail the typecheck
// until these are updated, so a shape change on either side breaks the test (round 127).
const keysOf = <T>(keys: Record<keyof T, true>) => Object.keys(keys).sort();
const ELECTION_KEYS = keysOf<PublishedElection>({
	id: true,
	name: true,
	name_url_safe: true,
	short_name: true,
	geom: true,
	is_primary: true,
	is_federal: true,
	is_state: true,
	polling_places_loaded: true,
	jurisdiction: true,
	polling_day: true,
	published_version: true,
	published_at: true,
	version_folder: true,
	files: true,
	map_image_url: true,
});
const UPCOMING_KEYS = keysOf<PublishedUpcomingElection>({
	id: true,
	name: true,
	polling_day: true,
	jurisdiction: true,
});
const POINT_PROPERTY_KEYS = keysOf<PublishedPointFeature['properties']>({
	noms: true,
	name: true,
	premises: true,
	state: true,
	ec_id: true,
	cf: true,
});
const CARD_KEYS = keysOf<PublishedCard>({
	name: true,
	premises: true,
	state: true,
	geom: true,
	address: true,
	divisions: true,
	entrance_desc: true,
	booth_info: true,
	wheelchair_access: true,
	wheelchair_access_description: true,
	chance_of_sausage: true,
	has_approved_subs: true,
	stall: true,
});
const STALL_KEYS = keysOf<PublishedCardStall>({
	noms: true,
	name: true,
	description: true,
	opening_hours: true,
	website: true,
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

/**
 * Fetch a fixture through the helper, failing the test if the helper returns an error.
 *
 * @param url - A same-origin `/data/...` path.
 * @returns The parsed file.
 */
async function load<T>(url: string): Promise<T> {
	const result = await fetchPublishedJSON<T>(url);
	if ('error' in result) {
		throw new Error(`Loading ${url} failed: ${JSON.stringify(result.error)}`);
	}
	return result.data;
}

describe('published data fixtures', () => {
	beforeEach(() => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => {
				const text = fixturesByURL.get(url);
				return text === undefined ? new Response('Not found', { status: 404 }) : new Response(text);
			}),
		);
	});

	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('loads every fixture file through the helper', async () => {
		const elections = await load<PublishedElectionsFile>(ELECTIONS_FILE_URL);
		const upcoming = await load<PublishedUpcomingElectionsFile>(UPCOMING_ELECTIONS_FILE_URL);
		expect(elections.length).toBeGreaterThan(0);
		expect(upcoming.length).toBeGreaterThan(0);
		for (const entry of upcoming) {
			expect(Object.keys(entry).sort()).toEqual(UPCOMING_KEYS);
		}

		const loaded = new Set([ELECTIONS_FILE_URL, UPCOMING_ELECTIONS_FILE_URL]);

		for (const election of elections) {
			expect(Object.keys(election).sort()).toEqual(ELECTION_KEYS);
			expect(Object.keys(election.files).sort()).toEqual(['cards', 'points', 'stalls', 'stats']);
			expect(election.files.points).toBe(`/data/${election.id}/${election.version_folder}/points.json`);

			// A federal election's stats cover Australia, its states and divisions; a state election's only the state.
			if (election.files.stats !== null) {
				expect(election.files.stats).toBe(`/data/${election.id}/${election.version_folder}/stats.json`);
				const stats = await load<object>(election.files.stats);
				loaded.add(election.files.stats);
				expect(Object.keys(stats).sort()).toEqual(
					election.is_federal ? ['australia', 'divisions', 'states'] : ['state'],
				);
			}
			expect(election.version_folder).toMatch(new RegExp(`^v${election.published_version}-\\d{14}$`));
			expect(election.polling_day).toMatch(/^\d{4}-\d{2}-\d{2}$/);

			const points = await load<PublishedPointsFile>(election.files.points);
			loaded.add(election.files.points);
			expect(points.features.length).toBeGreaterThan(0);

			// Every stall is at a booth in the points file.
			const stalls = await load<PublishedStallsFile>(election.files.stalls);
			loaded.add(election.files.stalls);
			const boothIds = points.features.map((feature) => feature.id);
			expect(Object.values(stalls).length).toBeGreaterThan(0);
			expect(boothIds).toEqual(expect.arrayContaining(Object.values(stalls)));

			// Every booth's card is in the card file its `cf` names, and only there.
			const cardFiles = new Map<string, PublishedCardFile>();
			for (const feature of points.features) {
				expect(Object.keys(feature).sort()).toEqual(['geometry', 'id', 'properties', 'type']);
				expect(Object.keys(feature.properties).sort()).toEqual(POINT_PROPERTY_KEYS);

				const url = getCardFileURL(election, feature.properties.cf);
				if (!cardFiles.has(url)) {
					cardFiles.set(url, await load<PublishedCardFile>(url));
					loaded.add(url);
				}

				const card = cardFiles.get(url)?.[String(feature.id)];
				expect(card?.name).toBe(feature.properties.name);
				expect(Object.keys(card ?? {}).sort()).toEqual(CARD_KEYS);
				expect(typeof card?.wheelchair_access_description).toBe('string');
				if (card?.stall) {
					expect(Object.keys(card.stall).sort()).toEqual(STALL_KEYS);
				}
			}

			const cardCount = [...cardFiles.values()].reduce((count, file) => count + Object.keys(file).length, 0);
			expect(cardCount).toBe(points.features.length);
		}

		// No fixture file is left unchecked.
		expect([...loaded].sort()).toEqual([...fixturesByURL.keys()].sort());
	});

	it('returns a missing file as an RTK Query HTTP error', async () => {
		expect(await fetchPublishedJSON('/data/missing.json')).toEqual({ error: { status: 404, data: 'Not found' } });
	});
});

describe('fetchPublishedJSON errors', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('returns a network failure as FETCH_ERROR', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
		expect(await fetchPublishedJSON(ELECTIONS_FILE_URL)).toEqual({
			error: { status: 'FETCH_ERROR', error: 'TypeError: Failed to fetch' },
		});
	});

	it('returns a body that is not JSON as PARSING_ERROR', async () => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>')));
		const result = await fetchPublishedJSON(ELECTIONS_FILE_URL);
		expect(result).toMatchObject({ error: { status: 'PARSING_ERROR', originalStatus: 200, data: '<html>' } });
	});
});

describe('loadPointsFile', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('shares one request between callers, and fetches again after a failure', async () => {
		const fetchMock = vi
			.fn()
			.mockResolvedValueOnce(new Response('', { status: 500 }))
			.mockResolvedValue(new Response('{"type":"FeatureCollection","features":[]}'));
		vi.stubGlobal('fetch', fetchMock);
		const url = '/data/1/v1-20270101000000/points.json';

		expect(await loadPointsFile(url)).toMatchObject({ error: { status: 500 } });

		const [first, second] = await Promise.all([loadPointsFile(url), loadPointsFile(url)]);
		expect(first).toEqual({ data: { type: 'FeatureCollection', features: [] } });
		expect(second).toBe(first);
		expect(await loadPointsFile(url)).toBe(first);
		expect(fetchMock).toHaveBeenCalledTimes(2);
	});
});
