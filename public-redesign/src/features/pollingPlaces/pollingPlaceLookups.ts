// Booth lookups over the points file, replacing Django's `polling_places/lookup/` and
// `polling_places/search/` (doc 20 B5, doc 15 §4.2).
import type { PublishedPointFeature } from '../../app/services/publishedDataTypes';

// The most booths a by-ids search returns, as the map click sends (doc 15 §4.4, round 70).
export const MAX_BY_IDS = 20;

export interface PollingPlaceLookupTerms {
	ec_id?: string;
	name?: string;
	// Occasionally some elections will have no premises names on polling places
	premises?: string;
	state?: string;
}

/**
 * Compare a booth's field with a permalink term the way Django's `iexact` does, with `_` read as a space.
 *
 * @param value - The booth's field, from the points file.
 * @param term - The term from the permalink.
 * @returns Whether they match.
 */
const matchesTerm = (value: string, term: string) => value.toUpperCase() === term.replaceAll('_', ' ').toUpperCase();

/**
 * Find a booth from a permalink's terms: a port of Django's `find_by_lookup_terms`
 * (`django/demsausage/app/sausage/polling_places.py`).
 *
 * 1. A numeric `ec_id` that matches exactly one booth.
 * 2. Otherwise `name` and `state`, plus `premises` when given: case-insensitive, with `_` as a space,
 *    matching exactly one booth.
 *
 * @param features - The election's points-file features.
 * @param terms - The lookup terms. Router params are already URL-decoded.
 * @returns The booth's feature, or undefined if no booth or more than one matches.
 *
 * @example
 * findPollingPlaceByLookupTerms(features, { name: 'Seaside_Surf_Club', state: 'NSW' });
 */
export function findPollingPlaceByLookupTerms(
	features: PublishedPointFeature[],
	terms: PollingPlaceLookupTerms,
): PublishedPointFeature | undefined {
	const { ec_id, name, premises, state } = terms;

	if (ec_id !== undefined && /^\d+$/.test(ec_id)) {
		const matches = features.filter((f) => f.properties.ec_id === Number(ec_id));
		if (matches.length === 1) {
			return matches[0];
		}
	}

	if (name !== undefined && state !== undefined) {
		const matches = features.filter(
			(f) =>
				matchesTerm(f.properties.name, name) &&
				matchesTerm(f.properties.state, state) &&
				(premises === undefined || matchesTerm(f.properties.premises, premises)),
		);
		if (matches.length === 1) {
			return matches[0];
		}
	}

	return undefined;
}

/**
 * Find the booths for a by-ids search, such as a map click on several booths.
 *
 * @param features - The election's points-file features.
 * @param ids - Booth ids. Only the first `MAX_BY_IDS` are used.
 * @returns The booths found, in points-file order. Unknown ids are left out, as Django did.
 */
export function findPollingPlacesByIds(features: PublishedPointFeature[], ids: number[]): PublishedPointFeature[] {
	const wanted = new Set(ids.slice(0, MAX_BY_IDS));
	return features.filter((f) => wanted.has(f.id));
}
