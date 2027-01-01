import * as Sentry from '@sentry/browser';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import pointsFile from '../../test-fixtures/data/901/v3-20270320093000/points.json';
import electionsFile from '../../test-fixtures/data/elections.json';
import { CardFileError, fetchPollingPlaceFromCardFile, isCardFileVersionPruned, loadCardFile } from './cardFiles';
import type { PublishedElection, PublishedPointsFile } from './publishedDataTypes';

vi.mock('@sentry/browser', () => ({ captureMessage: vi.fn() }));

const CARD_FILE = { '5001': { name: 'Harbourview Public School' } };

// The loader caches by URL for the life of the page, so each test uses its own URL.
let testNumber = 0;
const nextURL = () => `/data/901/v3-20270320093000/cards/test-${++testNumber}.json`;

/**
 * Stub fetch to answer with each of `statuses` in turn, then 200 with `CARD_FILE`.
 *
 * @param statuses - HTTP statuses for the first responses.
 * @returns The fetch mock.
 */
function stubFetch(...statuses: number[]) {
	const fetchMock = vi.fn(async () => {
		const status = statuses.shift();
		return status === undefined ? new Response(JSON.stringify(CARD_FILE)) : new Response('', { status });
	});
	vi.stubGlobal('fetch', fetchMock);
	return fetchMock;
}

describe('loadCardFile', () => {
	beforeEach(() => {
		vi.useFakeTimers();
	});

	afterEach(() => {
		vi.useRealTimers();
		vi.unstubAllGlobals();
		vi.mocked(Sentry.captureMessage).mockClear();
	});

	it('uses the cached file once it has loaded', async () => {
		const fetchMock = stubFetch();
		const url = nextURL();

		expect(await loadCardFile(url)).toEqual(CARD_FILE);
		expect(await loadCardFile(url)).toEqual(CARD_FILE);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});

	it('joins a request already in flight', async () => {
		const fetchMock = stubFetch();
		const url = nextURL();

		const [first, second] = await Promise.all([loadCardFile(url), loadCardFile(url)]);
		expect(first).toEqual(CARD_FILE);
		expect(second).toBe(first);
		expect(fetchMock).toHaveBeenCalledTimes(1);
	});

	it('retries after a failure, and reports only the first failure when a retry succeeds', async () => {
		const fetchMock = stubFetch(503, 503);
		const url = nextURL();

		const request = loadCardFile(url);
		await vi.runAllTimersAsync();

		expect(await request).toEqual(CARD_FILE);
		expect(fetchMock).toHaveBeenCalledTimes(3);
		expect(Sentry.captureMessage).toHaveBeenCalledTimes(1);
		expect(Sentry.captureMessage).toHaveBeenCalledWith(
			'Card file failed [503]',
			expect.objectContaining({ extra: { url, status: 503, attempt: 1 } }),
		);
	});

	it('waits before each retry, and longer before the second, so a struggling site can recover', async () => {
		const fetchMock = stubFetch(503, 503);
		const request = loadCardFile(nextURL());

		await vi.advanceTimersByTimeAsync(400);
		expect(fetchMock).toHaveBeenCalledTimes(1);
		await vi.advanceTimersByTimeAsync(200);
		expect(fetchMock).toHaveBeenCalledTimes(2);
		await vi.advanceTimersByTimeAsync(1000);
		expect(fetchMock).toHaveBeenCalledTimes(2);
		await vi.advanceTimersByTimeAsync(1000);
		expect(fetchMock).toHaveBeenCalledTimes(3);
		await request;
	});

	it('fails after two retries, with Sentry events on the first and final failures, and tries afresh next time', async () => {
		const fetchMock = stubFetch(500, 500, 500);
		const url = nextURL();

		const request = loadCardFile(url);
		const rejected = expect(request).rejects.toMatchObject({ url, status: 500, isVersionPruned: false });
		await vi.runAllTimersAsync();
		await rejected;

		expect(fetchMock).toHaveBeenCalledTimes(3);
		expect(vi.mocked(Sentry.captureMessage).mock.calls.map(([, context]) => context)).toEqual([
			expect.objectContaining({ level: 'warning', extra: { url, status: 500, attempt: 1 } }),
			expect.objectContaining({ level: 'error', extra: { url, status: 500, attempt: 3 } }),
		]);

		// Try again: the failed request isn't cached.
		expect(await loadCardFile(url)).toEqual(CARD_FILE);
		expect(fetchMock).toHaveBeenCalledTimes(4);
	});

	it('retries a network failure without sending it to Sentry', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
		const request = loadCardFile(nextURL());
		const rejected = expect(request).rejects.toMatchObject({ status: 'FETCH_ERROR' });
		await vi.runAllTimersAsync();
		await rejected;

		expect(fetch).toHaveBeenCalledTimes(3);
		expect(Sentry.captureMessage).not.toHaveBeenCalled();
	});

	it('reports a pruned version (a 404) at once, without retrying', async () => {
		const fetchMock = stubFetch(404);
		const url = nextURL();

		const error = await loadCardFile(url).catch((err: unknown) => err);
		expect(error).toBeInstanceOf(CardFileError);
		expect((error as CardFileError).isVersionPruned).toBe(true);
		expect(fetchMock).toHaveBeenCalledTimes(1);
		expect(Sentry.captureMessage).toHaveBeenCalledTimes(1);
	});
});

const fixtureFiles = import.meta.glob<string>('../../test-fixtures/data/**/*.json', {
	query: '?raw',
	import: 'default',
	eager: true,
});
// By id: other fixture elections (B9's election 2) sort before it.
const election = electionsFile.find((e) => e.id === 901) as PublishedElection;
const [booth] = (pointsFile as PublishedPointsFile).features;

describe('fetchPollingPlaceFromCardFile', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('builds the card the polling place card shows from the fixture election', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async (url: string) => new Response(fixtureFiles[`../../test-fixtures${url}`])),
		);

		expect(await fetchPollingPlaceFromCardFile(election, booth)).toEqual({
			data: {
				id: 5001,
				name: 'Harbourview Public School',
				premises: 'Harbourview Public School Hall',
				state: 'NSW',
				geom: { type: 'Point', coordinates: [151.209295, -33.86882] },
				address: '1 Example Street, Harbourview NSW 2000',
				divisions: ['Sydney'],
				entrance_desc: 'Enter from the front gate.',
				booth_info: 'Accessible parking at the rear.',
				wheelchair_access: 'Full',
				wheelchair_access_description: '',
				chance_of_sausage: 4,
				has_approved_subs: true,
				stall: {
					noms: { bbq: true, cake: true, free_text: 'Lemonade stand' },
					name: 'P&C Sausage Sizzle',
					description: 'Snags, cakes and lemonade all day.',
					opening_hours: '8am - 2pm',
					website: 'https://example.com/harbourview',
				},
			},
		});
	});

	it('returns a pruned version as an error asking for a reload', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response('', { status: 404 })),
		);
		const prunedElection = { files: { ...election.files, cards: '/data/901/v2-20270319093000/cards/' } };

		const result = await fetchPollingPlaceFromCardFile(prunedElection, booth);
		expect('error' in result && isCardFileVersionPruned(result.error)).toBe(true);
	});
});
