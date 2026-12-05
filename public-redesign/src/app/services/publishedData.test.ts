import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ELECTIONS_FILE_URL, UPCOMING_ELECTIONS_FILE_URL, fetchPublishedJSON, getCardFileURL } from './publishedData';
import type {
	PublishedCardFile,
	PublishedElectionsFile,
	PublishedPointsFile,
	PublishedUpcomingElectionsFile,
} from './publishedDataTypes';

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

		const loaded = new Set([ELECTIONS_FILE_URL, UPCOMING_ELECTIONS_FILE_URL]);

		for (const election of elections) {
			expect(election.files.points).toBe(`/data/${election.id}/${election.version_folder}/points.json`);
			expect(election.version_folder).toMatch(new RegExp(`^v${election.published_version}-\\d{14}$`));
			expect(election.polling_day).toMatch(/^\d{4}-\d{2}-\d{2}$/);

			const points = await load<PublishedPointsFile>(election.files.points);
			loaded.add(election.files.points);
			expect(points.features.length).toBeGreaterThan(0);

			// Every booth's card is in the card file its `cf` names, and only there.
			const cardFiles = new Map<string, PublishedCardFile>();
			for (const feature of points.features) {
				const url = getCardFileURL(election, feature.properties.cf);
				if (!cardFiles.has(url)) {
					cardFiles.set(url, await load<PublishedCardFile>(url));
					loaded.add(url);
				}

				const card = cardFiles.get(url)?.[String(feature.id)];
				expect(card?.name).toBe(feature.properties.name);
				expect(typeof card?.wheelchair_access_description).toBe('string');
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
