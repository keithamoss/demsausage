// Nearby search in the browser (doc 15 §4.2, B6): the booths closest to a point, from the points file.
// It follows Django's `polling_places/nearby/` (`LonLatFilter` and `find_by_distance()`), but measures on a
// sphere, where PostGIS uses the Earth's slightly squashed shape. Distances are up to about 0.5% different,
// so booths at almost the same distance can swap places (round 166).
import { getDistance } from 'ol/sphere';
import type { PublishedPointFeature } from './publishedDataTypes';

// LonLatFilter: search within 50 km, and only if nothing is that close, within 1,000 km. Either way, the
// nearest 15.
const SEARCH_RADIUS_KM = 50;
const FALLBACK_RADIUS_KM = 1000;
const RESULT_LIMIT = 15;

/**
 * Find the booths nearest a point, as `polling_places/nearby/` does: the nearest 15 within 50 km, or if
 * there are none, the nearest 15 within 1,000 km. Nearest first.
 *
 * Django orders by distance alone, so booths at exactly the same distance come back in whatever order
 * PostGIS reads them. Here they go by id, so the order is at least stable.
 *
 * @param features - The election's booths, from its points file.
 * @param lon - The search point's longitude.
 * @param lat - The search point's latitude.
 * @returns The booths found, each with its distance in kilometres; empty if none is within 1,000 km.
 */
export function findNearbyFeatures(
	features: PublishedPointFeature[],
	lon: number,
	lat: number,
): { feature: PublishedPointFeature; distanceKm: number }[] {
	const withinFallback = features
		.map((feature) => {
			return { feature, distanceKm: getDistance([lon, lat], feature.geometry.coordinates) / 1000 };
		})
		.filter(({ distanceKm }) => distanceKm <= FALLBACK_RADIUS_KM)
		.sort((a, b) => a.distanceKm - b.distanceKm || a.feature.id - b.feature.id);

	const withinSearch = withinFallback.filter(({ distanceKm }) => distanceKm <= SEARCH_RADIUS_KM);
	return (withinSearch.length > 0 ? withinSearch : withinFallback).slice(0, RESULT_LIMIT);
}
