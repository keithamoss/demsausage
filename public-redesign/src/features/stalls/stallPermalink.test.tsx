import { configureStore } from '@reduxjs/toolkit';
import { renderToStaticMarkup } from 'react-dom/server';
import { Provider } from 'react-redux';
import { Route, Routes } from 'react-router-dom';
import { StaticRouter } from 'react-router-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../app/services/api';
import { electionsApi } from '../../app/services/elections';
import { pollingPlacesApi } from '../../app/services/pollingPlaces';
import pointsFile from '../../test-fixtures/data/901/v3-20270320093000/points.json';
import stallsFile from '../../test-fixtures/data/901/v3-20270320093000/stalls.json';
import electionsFile from '../../test-fixtures/data/elections.json';
import StallPermalinkEntrypoint from './stallPermalink';

// `api.ts` imports `utils.ts`, which reads `window` on load. The tests run in Node.
vi.hoisted(() => {
	vi.stubGlobal('window', {});
});

// The icons are drawn with the browser's DOMParser, which Node doesn't have.
vi.mock('../icons/iconHelpers', () => ({ getAllFoodsAvailableOnStalls: vi.fn() }));

// A static render doesn't navigate, so show where it would go.
vi.mock('react-router-dom', async (importOriginal) => ({
	...(await importOriginal<typeof import('react-router-dom')>()),
	Navigate: ({ to }: { to: string }) => `redirects to ${to}`,
}));

const ELECTION = 'new_south_wales_election_2027';
const NO_LONGER_WORKS = 'This link no longer works. Find the booth on the map.';

/**
 * Render a stall link once its files have loaded.
 *
 * @param url - The path to render, for example `/nsw_2027/stalls/123/`.
 * @param stallsStatus - The status the stalls file answers with.
 * @returns The rendered HTML.
 */
async function renderAt(url: string, stallsStatus = 200) {
	vi.stubGlobal('fetch', async (file: string) => {
		if (file.endsWith('/stalls.json')) {
			return new Response(JSON.stringify(stallsFile), { status: stallsStatus });
		}
		return new Response(JSON.stringify(file.endsWith('/points.json') ? pointsFile : electionsFile));
	});
	const store = configureStore({
		reducer: { [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});
	await store.dispatch(electionsApi.endpoints.getElections.initiate());
	const stallId = new URL(url, 'https://site.example').pathname.split('/')[3];
	await store.dispatch(
		pollingPlacesApi.endpoints.getPollingPlaceByStallIdLookup.initiate({ electionId: 901, stallId }),
	);

	return renderToStaticMarkup(
		<Provider store={store}>
			<StaticRouter location={url}>
				<Routes>
					<Route path="/:election_name/stalls/:stall_id/" element={<StallPermalinkEntrypoint />} />
				</Routes>
			</StaticRouter>
		</Provider>,
	);
}

describe('StallPermalinkEntrypoint', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
		vi.stubGlobal('window', {});
	});

	it("goes to the stall's booth, keeping the query string", async () => {
		expect(await renderAt(`/${ELECTION}/stalls/7006/?embed=1`)).toBe(
			`redirects to /${ELECTION}/polling_places/Seaside_Surf_Club/Clubhouse/NSW/?embed=1`,
		);
	});

	it.each([`/${ELECTION}/stalls/123/`, `/${ELECTION}/stalls/not-a-number/`])(
		'tells the user a link to an unknown stall no longer works, with a link to the map (%s)',
		async (url) => {
			const html = await renderAt(url);

			expect(html).toContain(NO_LONGER_WORKS);
			expect(html).toContain(`href="/${ELECTION}/"`);
		},
	);

	it('keeps the map link on this site for an unknown election with slashes in its name', async () => {
		const html = await renderAt('/%2Fother.example/stalls/7006/');

		expect(html).toContain(NO_LONGER_WORKS);
		expect(html).toContain('href="/%2Fother.example/"');
	});

	it.each([
		[500, 'Try again'],
		[404, 'Please reload the page'],
	])('offers a way on when the stalls file answers %i', async (status, text) => {
		const html = await renderAt(`/${ELECTION}/stalls/7006/`, status);

		expect(html).toContain(text);
		expect(html).not.toContain(NO_LONGER_WORKS);
	});
});
