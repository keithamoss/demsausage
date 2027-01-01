import { configureStore } from '@reduxjs/toolkit';
import { renderToString } from 'react-dom/server';
import { HelmetProvider } from 'react-helmet-async';
import { Provider } from 'react-redux';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../app/services/api';
import { type Election, electionsApi } from '../../app/services/elections';
import type { ISausagelyticsFederalStats, ISausagelyticsStateStats } from '../../app/services/electionsStats';
import type { PublishedElection, PublishedElectionsFile } from '../../app/services/publishedDataTypes';
import Sausagelytics from './Sausagelytics';
import SausagelyticsFederal from './SausagelyticsFederal';
import SausagelyticsState from './SausagelyticsState';

// `app/utils.ts` reads `window` when imported; the tests run in Node, without a DOM.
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

const fetchMock = vi.fn(async (url: string) => {
	const text = fixturesByURL.get(url);
	return text === undefined ? new Response('Not found', { status: 404 }) : new Response(text);
});

/** A store with just the API slice, which is all the Sausagelytics page reads. */
const makeStore = () =>
	configureStore({
		reducer: { [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});

/**
 * Load the fixture elections, then the given election's stats, through the RTK Query endpoints.
 *
 * @param isFederal - Whether to pick the fixtures' federal or state election.
 * @returns The election and its stats.
 */
async function loadStats(isFederal: boolean) {
	const store = makeStore();

	const elections = await store.dispatch(electionsApi.endpoints.getElections.initiate()).unwrap();
	const election = Object.values(elections.entities).find((e) => e.is_federal === isFederal) as Election;
	expect(election.files.stats).not.toBeNull();

	const stats = await store
		.dispatch(electionsApi.endpoints.getElectionStats.initiate(election.files.stats as string))
		.unwrap();
	return { election, stats };
}

describe('Sausagelytics from the published stats files (B9)', () => {
	beforeEach(() => {
		vi.stubGlobal('fetch', fetchMock);
	});

	afterEach(() => {
		fetchMock.mockClear();
		vi.unstubAllGlobals();
	});

	it('renders a federal election', async () => {
		const { election, stats } = await loadStats(true);
		const html = renderToString(
			<SausagelyticsFederal election={election} stats={stats as ISausagelyticsFederalStats} />,
		);

		expect(html).toContain('Polling booths with sausage sizzles');
		// The headline number: 49 of the fixture's 120 booths have a sausage sizzle.
		expect(html).toMatch(/>49<\//);
		expect(html).toContain('VIC');
		expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(['/data/elections.json', election.files.stats]);
	});

	it('renders a state election', async () => {
		const { election, stats } = await loadStats(false);
		const html = renderToString(<SausagelyticsState election={election} stats={stats as ISausagelyticsStateStats} />);

		expect(html).toContain('Polling booths with sausage sizzles');
		// 3 of the fixture's 8 booths have a sausage sizzle.
		expect(html).toContain('37.5%');
		expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(['/data/elections.json', election.files.stats]);
	});

	/**
	 * Render the Sausagelytics page for the fixtures' state election, listed without a stats file.
	 *
	 * @returns The page's HTML.
	 */
	async function renderStateElectionWithoutStats() {
		// `isElectionLive()` reads the location, for its `/debug/?live=true` override.
		vi.stubGlobal('window', { location: { pathname: '/', search: '' } });
		const elections: PublishedElectionsFile = JSON.parse(fixturesByURL.get('/data/elections.json') as string);
		const noStats = elections.map((e) => (e.is_federal ? e : { ...e, files: { ...e.files, stats: null } }));
		fetchMock.mockImplementationOnce(async () => new Response(JSON.stringify(noStats)));

		const store = makeStore();
		await store.dispatch(electionsApi.endpoints.getElections.initiate());
		const election = noStats.find((e) => !e.is_federal) as PublishedElection;

		return renderToString(
			<Provider store={store}>
				<HelmetProvider>
					<MemoryRouter initialEntries={[`/sausagelytics/${election.name_url_safe}/`]}>
						<Routes>
							<Route path="/sausagelytics/:election_name?/" element={<Sausagelytics />} />
						</Routes>
					</MemoryRouter>
				</HelmetProvider>
			</Provider>,
		);
	}

	it('says stats come after polling day, without a request, for an open election with no stats file', async () => {
		// Before the fixture NSW election's polling day (27 March 2027).
		vi.useFakeTimers({ toFake: ['Date'], now: new Date('2027-03-01T00:00:00Z') });
		const html = await renderStateElectionWithoutStats();
		vi.useRealTimers();

		expect(html).toContain('Stats will be available after polling day.');
		expect(html).not.toContain('hit a snag');
		expect(fetchMock.mock.calls.map(([url]) => url)).toEqual(['/data/elections.json']);
	});

	it('says there are no stats for a closed election with no stats file', async () => {
		vi.useFakeTimers({ toFake: ['Date'], now: new Date('2027-04-01T00:00:00Z') });
		const html = await renderStateElectionWithoutStats();
		vi.useRealTimers();

		expect(html).toContain('No stats are available for this election.');
		expect(html).not.toContain('hit a snag');
	});
});
