import type { View } from 'ol';
import { type NavigateFunction, type Params, generatePath } from 'react-router-dom';
import { createMapViewURLPathComponent } from '../../../features/map/mapHelpers';
import type { Election } from '../../services/elections';
import { addComponentToEndOfURLPath, getURLParams } from './navigationHelpers';

export const navigateToElectionFromElectionNameInURL = (params: Params<string>, navigate: NavigateFunction) => {
	// We handle going to all of these routes:
	// /:election_name/
	const { urlElectionName } = getURLParams(params);

	if (urlElectionName === undefined) {
		return;
	}

	navigate(`/${urlElectionName}/`);
};

export const navigateToElection = (navigate: NavigateFunction, election: Election, view: View) => {
	// We handle going to all of these routes:
	// /:election_name/m/:map_lat_lon_zoom/
	const mapViewString = createMapViewURLPathComponent(view);

	if (mapViewString !== undefined) {
		navigate(`/${election.name_url_safe}/m/${mapViewString}/`, { state: { updateMapView: true } });
	}
};

export const navigateToElectionAndReplace = (navigate: NavigateFunction, election: Election, view: View) => {
	// We handle going to all of these routes:
	// /:election_name/
	const mapViewString = createMapViewURLPathComponent(view);

	if (mapViewString !== undefined) {
		// Keep the query string, such as an embed's `?embed=1` (B10).
		navigate(
			{ pathname: `/${election.name_url_safe}/m/${mapViewString}/`, search: window.location.search },
			{ state: { updateMapView: true }, replace: true },
		);
	}
};

export const addURLMapLatLonZoomToCurrentPathAndNavigateAndReplace = (
	params: Params<string>,
	navigate: NavigateFunction,
	lastMatchedRoutePath: string | undefined,
	view: View,
) => {
	if (lastMatchedRoutePath !== undefined) {
		const mapViewString = createMapViewURLPathComponent(view);

		if (mapViewString !== undefined) {
			// `generatePath` doesn't encode, and the router has decoded the params, so a booth name with a `/`
			// (encoded as `%2F` by the site's and A22's permalinks) would split into two path segments (B5).
			const { polling_place_name, polling_place_premises } = params;
			const generatedPath = generatePath(lastMatchedRoutePath, {
				...params,
				polling_place_name: polling_place_name !== undefined ? encodeURIComponent(polling_place_name) : undefined,
				polling_place_premises:
					polling_place_premises !== undefined ? encodeURIComponent(polling_place_premises) : undefined,
				map_lat_lon_zoom: mapViewString,
			});

			// Keep the query string, such as an embed's `?embed=1` (B10).
			navigate((generatedPath.endsWith('/') === true ? generatedPath : `${generatedPath}/`) + window.location.search, {
				state: { updateMapView: true },
				replace: true,
			});
		}
	}
};

/**
 * Put the map's view in the URL once the map stops moving.
 *
 * While a drawer (search results or a booth's card) is open it covers the map, so the move is the first draw
 * settling the URL's view, for example `z12` becoming `z12.00000`. The drawer's route is kept and the URL
 * replaced; going to the map route here bounced direct `/search/by_ids/` and booth links to the map (B5).
 * Otherwise the user moved the map, and the map route gets a new history entry, as before.
 *
 * @param params - The route's params.
 * @param navigate - The router's `navigate`.
 * @param pathname - The current URL path.
 * @param lastMatchedRoutePath - The matched route's path, from `useCurrentPath()`.
 * @param view - The map's view.
 */
export const navigateToMapViewAfterMove = (
	params: Params<string>,
	navigate: NavigateFunction,
	pathname: string,
	lastMatchedRoutePath: string | undefined,
	view: View,
) => {
	const mapViewString = createMapViewURLPathComponent(view);
	if (mapViewString === undefined || pathname.includes(mapViewString) === true) {
		return;
	}

	if (pathname.includes('/search/') === true || pathname.includes('/polling_places/') === true) {
		addURLMapLatLonZoomToCurrentPathAndNavigateAndReplace(params, navigate, lastMatchedRoutePath, view);
	} else {
		navigateToMapWithoutUpdatingTheView(params, navigate, mapViewString);
	}
};

export const navigateToMapAndUpdateMapWithNewView = (
	params: Params<string>,
	navigate: NavigateFunction,
	view: View,
) => {
	const { urlElectionName } = getURLParams(params);

	if (urlElectionName === undefined) {
		return;
	}

	const mapViewString = createMapViewURLPathComponent(view);

	if (mapViewString !== undefined) {
		navigateToMap(params, navigate, mapViewString, { updateMapView: true });
	}
};

export const navigateToMapUsingURLParamsWithoutUpdatingTheView = (
	params: Params<string>,
	navigate: NavigateFunction,
) => {
	const { urlMapLatLonZoom } = getURLParams(params);

	if (urlMapLatLonZoom !== undefined) {
		navigateToMapWithoutUpdatingTheView(params, navigate, urlMapLatLonZoom);
	}
};

// Not passing `state` of `{ updateMapView: true }` means we don't update the map's view when the URL changes
export const navigateToMapWithoutUpdatingTheView = (
	params: Params<string>,
	navigate: NavigateFunction,
	mapLatLonZoom: string,
) => navigateToMap(params, navigate, mapLatLonZoom);

export const navigateToMap = (
	params: Params<string>,
	navigate: NavigateFunction,
	mapLatLonZoom: string,
	state?: object,
) => {
	// We handle going to all of these routes:
	// /:election_name/gps/:gps_lon_lat/m/:map_lat_lon_zoom/
	// /:election_name/place/:search_term/:place_lon_lat/m/:map_lat_lon_zoom/
	// /:election_name/place/:search_term/m/:map_lat_lon_zoom/
	// /:election_name/by_ids/:polling_place_ids/m/:map_lat_lon_zoom/
	// /:election_name/:map_lat_lon_zoom?/
	const { urlElectionName, urlSearchTerm, urlLonLat, urlGPSLonLat, urlPollingPlaceIds } = getURLParams(params);

	if (urlElectionName === undefined) {
		return;
	}

	// Keep the query string, such as an embed's `?embed=1`, as the map moves (B10).
	const { search } = window.location;

	if (urlPollingPlaceIds !== undefined) {
		navigate(
			addComponentToEndOfURLPath(`/${urlElectionName}/by_ids/${urlPollingPlaceIds}/`, `m/${mapLatLonZoom}`) + search,
			{
				state,
			},
		);
	} else if (urlGPSLonLat !== undefined) {
		navigate(addComponentToEndOfURLPath(`/${urlElectionName}/gps/${urlGPSLonLat}/`, `m/${mapLatLonZoom}`) + search, {
			state,
		});
	} else if (urlSearchTerm !== undefined && urlLonLat !== undefined) {
		navigate(
			addComponentToEndOfURLPath(`/${urlElectionName}/place/${urlSearchTerm}/${urlLonLat}/`, `m/${mapLatLonZoom}`) +
				search,
			{
				state,
			},
		);
	} else if (urlSearchTerm !== undefined) {
		navigate(addComponentToEndOfURLPath(`/${urlElectionName}/place/${urlSearchTerm}/`, `m/${mapLatLonZoom}`) + search, {
			state,
		});
	} else {
		navigate(addComponentToEndOfURLPath(`/${urlElectionName}/`, `m/${mapLatLonZoom}`) + search, {
			state,
		});
	}
};
