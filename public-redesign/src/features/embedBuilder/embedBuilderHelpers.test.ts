import type { View } from 'ol';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Election } from '../../app/services/elections';

/**
 * Load the helpers fresh, as on a page load at the given query string and user agent.
 *
 * @param search - The page's query string.
 * @param userAgent - The browser's user agent.
 * @returns The helpers module.
 */
async function loadAt(search: string, userAgent = 'Mozilla/5.0') {
	vi.resetModules();
	vi.stubGlobal('window', { location: { search } });
	vi.stubGlobal('navigator', { userAgent });
	return import('./embedBuilderHelpers');
}

describe('isEmbedModeActive', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it.each(['?embed=1', '?embed', '?s=1&embed=1'])(
		'is on for an embed page (%s) in a normal browser',
		async (search) => {
			expect((await loadAt(search)).isEmbedModeActive()).toBe(true);
		},
	);

	it('is on for the screenshot service', async () => {
		expect((await loadAt('', 'Firefox Demsausage-Webdriver-Screenshot-Service')).isEmbedModeActive()).toBe(true);
	});

	it('is off for the normal site', async () => {
		expect((await loadAt('')).isEmbedModeActive()).toBe(false);
	});
});

describe('navigateToElectionAndReplace', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it("keeps an embed's query string when it adds the map view", async () => {
		vi.stubGlobal('window', { location: { search: '?embed=1' } });
		const { navigateToElectionAndReplace } = await import('../../app/routing/navigationHelpers/navigationHelpersMap');
		const { fromLonLat } = await import('ol/proj');
		const navigate = vi.fn();
		const view = { getCenter: () => fromLonLat([151.2093, -33.8688]), getZoom: () => 12 } as unknown as View;

		navigateToElectionAndReplace(navigate, { name_url_safe: 'nsw_2027' } as Election, view);

		expect(navigate).toHaveBeenCalledWith(
			{ pathname: '/nsw_2027/m/@-33.86880,151.2093,z12.00000/', search: '?embed=1' },
			expect.objectContaining({ replace: true }),
		);
	});

	it("keeps an embed's query string as the map moves", async () => {
		vi.stubGlobal('window', { location: { search: '?embed=1' } });
		const { navigateToMapWithoutUpdatingTheView } = await import(
			'../../app/routing/navigationHelpers/navigationHelpersMap'
		);
		const navigate = vi.fn();

		navigateToMapWithoutUpdatingTheView({ election_name: 'nsw_2027' }, navigate, '@-33.86880,151.2093,z12.00000');

		expect(navigate).toHaveBeenCalledWith('/nsw_2027/m/@-33.86880,151.2093,z12.00000/?embed=1', { state: undefined });
	});

	it("keeps an embed's query string when a cluster of booths is clicked", async () => {
		vi.stubGlobal('window', { location: { search: '?embed=1' } });
		const { navigateToSearchPollingPlacesByIds } = await import(
			'../../app/routing/navigationHelpers/navigationHelpersSearch'
		);
		const navigate = vi.fn();
		const params = { election_name: 'nsw_2027', map_lat_lon_zoom: '@-33.86880,151.2093,z12.00000' };

		navigateToSearchPollingPlacesByIds(params, navigate, [5001, 5002]);

		expect(navigate.mock.calls[0][0]).toBe(
			'/nsw_2027/search/by_ids/5001,5002/m/@-33.86880,151.2093,z12.00000/?embed=1',
		);
	});
});
