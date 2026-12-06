import type { View } from 'ol';
import { fromLonLat } from 'ol/proj';
import { type Params, matchPath } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	addURLMapLatLonZoomToCurrentPathAndNavigateAndReplace,
	navigateToMapViewAfterMove,
} from './navigationHelpersMap';

const ROUTE =
	'/:election_name/polling_places/:polling_place_name/:polling_place_premises/:polling_place_state/m?/:map_lat_lon_zoom?/';

/**
 * Match a URL to the booth route the way the router does: it decodes each path segment, keeping `/` as
 * `%2F` while matching, and `matchPath` then turns `%2F` back into `/` in the params.
 *
 * @param url - A booth URL, encoded as the site and A22's emails build it.
 * @returns The route's params.
 */
const routerParams = (url: string): Params<string> =>
	matchPath(
		ROUTE,
		url
			.split('/')
			.map((segment) => decodeURIComponent(segment).replace(/\//g, '%2F'))
			.join('/'),
	)?.params ?? {};

describe('addURLMapLatLonZoomToCurrentPathAndNavigateAndReplace', () => {
	it("keeps a booth name with a / in one path segment, as A22's emails encode it", () => {
		const url = "/nsw_2027/polling_places/St_Mary's_P%26C_%2F_Hall/Hall_A_(rear)/NSW/";
		const params = routerParams(url);
		expect(params.polling_place_name).toBe("St_Mary's_P&C_/_Hall");

		const navigate = vi.fn();
		const view = { getCenter: () => [0, 0], getZoom: () => 5 } as unknown as View;
		addURLMapLatLonZoomToCurrentPathAndNavigateAndReplace(params, navigate, ROUTE, view);

		const newURL: string = navigate.mock.calls[0][0];
		expect(newURL.startsWith(url)).toBe(true);
		expect(routerParams(newURL)).toMatchObject({
			polling_place_name: "St_Mary's_P&C_/_Hall",
			polling_place_premises: 'Hall_A_(rear)',
			polling_place_state: 'NSW',
		});
	});
});

describe('navigateToMapViewAfterMove', () => {
	// The map route keeps the page's query string (B10), so the helpers read `window.location`.
	beforeEach(() => {
		vi.stubGlobal('window', { location: { search: '' } });
	});
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	// The view the map settles on for a URL ending `@-33.86880,151.2093,z12`.
	const view = { getCenter: () => fromLonLat([151.2093, -33.8688]), getZoom: () => 12 } as unknown as View;

	it('keeps a direct by-ids link on its route as the map settles its view', () => {
		const route = '/:election_name/search/by_ids/:polling_place_ids/m/:map_lat_lon_zoom/';
		const url = '/nsw_2027/search/by_ids/5001,5002/m/@-33.86880,151.2093,z12/';
		const navigate = vi.fn();

		navigateToMapViewAfterMove(matchPath(route, url)?.params ?? {}, navigate, url, route, view);

		expect(navigate).toHaveBeenCalledWith(
			'/nsw_2027/search/by_ids/5001,5002/m/@-33.86880,151.2093,z12.00000/',
			expect.objectContaining({ replace: true }),
		);
	});

	it('keeps a by-ids map link on its route as the map settles its view', () => {
		const route = '/:election_name/by_ids/:polling_place_ids/m/:map_lat_lon_zoom/';
		const url = '/nsw_2027/by_ids/5001,5002/m/@-33.86880,151.2093,z12/';
		const navigate = vi.fn();

		navigateToMapViewAfterMove(matchPath(route, url)?.params ?? {}, navigate, url, route, view);

		expect(navigate).toHaveBeenCalledWith('/nsw_2027/by_ids/5001,5002/m/@-33.86880,151.2093,z12.00000/', {
			state: undefined,
		});
	});

	it('goes to the map route when the user moves the map', () => {
		const route = '/:election_name/m/:map_lat_lon_zoom?/';
		const url = '/nsw_2027/m/@-33.80000,151.1000,z10.00000/';
		const navigate = vi.fn();

		navigateToMapViewAfterMove(matchPath(route, url)?.params ?? {}, navigate, url, route, view);

		expect(navigate).toHaveBeenCalledWith('/nsw_2027/m/@-33.86880,151.2093,z12.00000/', { state: undefined });
	});
});
