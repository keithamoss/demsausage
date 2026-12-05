// Nearby search in the browser (doc 15 §4.2, B6): the booths closest to a point, from the points file.
// It matches Django's `polling_places/nearby/` (`LonLatFilter` and `find_by_distance()`), checked against
// Django's own results in `shared/test-vectors/nearby.json`.
import type { PublishedPointFeature } from './publishedDataTypes';

// LonLatFilter: search within 50 km, and only if nothing is that close, within 1,000 km. Either way, the
// nearest 15.
const SEARCH_RADIUS_KM = 50;
const FALLBACK_RADIUS_KM = 1000;
const RESULT_LIMIT = 15;

// The WGS84 ellipsoid. Booth locations are a PostGIS geography, whose distances are on this spheroid, not a
// sphere; a sphere is up to about 0.5% out, enough to move a booth across the 50 km line.
const WGS84_A = 6378137;
const WGS84_F = 1 / 298.257223563;
const WGS84_B = WGS84_A * (1 - WGS84_F);

/**
 * The distance between two points on the WGS84 spheroid, by Vincenty's inverse formula.
 *
 * Within 1,000 km it agrees with PostGIS's geography distance to well under a millimetre. For nearly
 * antipodal points the iteration may not settle; it stops after 200 rounds, and the rough answer it gives
 * is still far beyond the search radius.
 *
 * @param lon1 - The first point's longitude, in degrees.
 * @param lat1 - The first point's latitude, in degrees.
 * @param lon2 - The second point's longitude, in degrees.
 * @param lat2 - The second point's latitude, in degrees.
 * @returns The distance in metres.
 *
 * @example
 * geodesicDistanceMetres(144.492503, -29.730164, 144.492503, -30.180764); // 49949.77...
 */
export function geodesicDistanceMetres(lon1: number, lat1: number, lon2: number, lat2: number): number {
	const toRadians = Math.PI / 180;
	const L = (lon2 - lon1) * toRadians;
	const U1 = Math.atan((1 - WGS84_F) * Math.tan(lat1 * toRadians));
	const U2 = Math.atan((1 - WGS84_F) * Math.tan(lat2 * toRadians));
	const sinU1 = Math.sin(U1);
	const cosU1 = Math.cos(U1);
	const sinU2 = Math.sin(U2);
	const cosU2 = Math.cos(U2);

	// Iterate on lambda, the longitude difference on the auxiliary sphere.
	let lambda = L;
	let sinSigma = 0;
	let cosSigma = 0;
	let sigma = 0;
	let cos2Alpha = 0;
	let cos2SigmaM = 0;
	for (let i = 0; i < 200; i++) {
		const sinLambda = Math.sin(lambda);
		const cosLambda = Math.cos(lambda);
		sinSigma = Math.hypot(cosU2 * sinLambda, cosU1 * sinU2 - sinU1 * cosU2 * cosLambda);
		if (sinSigma === 0) {
			return 0;
		}
		cosSigma = sinU1 * sinU2 + cosU1 * cosU2 * cosLambda;
		sigma = Math.atan2(sinSigma, cosSigma);
		const sinAlpha = (cosU1 * cosU2 * sinLambda) / sinSigma;
		cos2Alpha = 1 - sinAlpha * sinAlpha;
		// On the equator cos2Alpha is 0, and so is this term.
		cos2SigmaM = cos2Alpha === 0 ? 0 : cosSigma - (2 * sinU1 * sinU2) / cos2Alpha;
		const C = (WGS84_F / 16) * cos2Alpha * (4 + WGS84_F * (4 - 3 * cos2Alpha));
		const previousLambda = lambda;
		lambda =
			L +
			(1 - C) *
				WGS84_F *
				sinAlpha *
				(sigma + C * sinSigma * (cos2SigmaM + C * cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM)));
		if (Math.abs(lambda - previousLambda) < 1e-12) {
			break;
		}
	}

	const u2 = (cos2Alpha * (WGS84_A * WGS84_A - WGS84_B * WGS84_B)) / (WGS84_B * WGS84_B);
	const A = 1 + (u2 / 16384) * (4096 + u2 * (-768 + u2 * (320 - 175 * u2)));
	const B = (u2 / 1024) * (256 + u2 * (-128 + u2 * (74 - 47 * u2)));
	const deltaSigma =
		B *
		sinSigma *
		(cos2SigmaM +
			(B / 4) *
				(cosSigma * (-1 + 2 * cos2SigmaM * cos2SigmaM) -
					(B / 6) * cos2SigmaM * (-3 + 4 * sinSigma * sinSigma) * (-3 + 4 * cos2SigmaM * cos2SigmaM)));
	return WGS84_B * A * (sigma - deltaSigma);
}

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
			const [featureLon, featureLat] = feature.geometry.coordinates;
			return { feature, distanceKm: geodesicDistanceMetres(lon, lat, featureLon, featureLat) / 1000 };
		})
		.filter(({ distanceKm }) => distanceKm <= FALLBACK_RADIUS_KM)
		.sort((a, b) => a.distanceKm - b.distanceKm || a.feature.id - b.feature.id);

	const withinSearch = withinFallback.filter(({ distanceKm }) => distanceKm <= SEARCH_RADIUS_KM);
	return (withinSearch.length > 0 ? withinSearch : withinFallback).slice(0, RESULT_LIMIT);
}
