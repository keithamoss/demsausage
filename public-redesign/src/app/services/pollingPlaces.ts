import { createEntityAdapter } from '@reduxjs/toolkit';
import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';
import { selectElectionById } from '../../features/elections/electionsSlice';
import {
	findPollingPlaceByLookupTerms,
	findPollingPlacesByIds,
} from '../../features/pollingPlaces/pollingPlaceLookups';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';
import type { RootState } from '../store';
import { api } from './api';
import { CARD_FILE_ERROR, fetchPollingPlaceFromCardFile } from './cardFiles';
import type { Election } from './elections';
import { findNearbyFeatures } from './nearby';
import { fetchPublishedJSON, loadPointsFile } from './publishedData';
import type { PublishedPointFeature, PublishedPointsFile, PublishedStallsFile } from './publishedDataTypes';

export const pollingPlacesAdapter = createEntityAdapter<IPollingPlace>();

const initialState = pollingPlacesAdapter.getInitialState();
export { initialState as initialPollingPlacesState };

const NOT_FOUND: FetchBaseQueryError = { status: 404, data: 'Not found' };
// The error `isCardFileVersionPruned()` recognises, for a pruned points file.
const PRUNED: FetchBaseQueryError = { status: 'CUSTOM_ERROR', error: CARD_FILE_ERROR, data: { isVersionPruned: true } };

/**
 * The error to show for a points or stalls file that failed to load.
 *
 * The URL comes from the tab's own `elections.json`, so a 404 means its version was pruned, as for a card
 * file (round 134): the pruned-version error, so the reload message shows rather than Try again.
 *
 * @param error - The file's error, from `loadPointsFile()` or `fetchPublishedJSON()`.
 * @returns The pruned-version error for a 404, otherwise `error`.
 */
export const toPointsFileError = (error: FetchBaseQueryError): FetchBaseQueryError =>
	error.status === 404 ? PRUNED : error;

/**
 * Load an election's points file for a booth lookup, sharing the map's request (B5).
 *
 * @param state - The store's state, for the elections list.
 * @param electionId - The election's id.
 * @returns `{ data }` with the election and its points file, otherwise `{ error }`: a 404 for an
 *   election that isn't in `elections.json`, the pruned-version error if the points file is gone, or
 *   the points file's other error.
 */
async function loadElectionPoints(
	state: RootState,
	electionId: number,
): Promise<{ data: { election: Election; points: PublishedPointsFile } } | { error: FetchBaseQueryError }> {
	const election = selectElectionById(state, electionId);
	if (election === undefined) {
		return { error: NOT_FOUND };
	}

	const result = await loadPointsFile(election.files.points);
	if ('error' in result) {
		return { error: toPointsFileError(result.error) };
	}
	return { data: { election, points: result.data } };
}

export const pollingPlacesApi = api.injectEndpoints({
	endpoints: (builder) => ({
		// Nearby search, from the points file and the card files rather than `polling_places/nearby/` (B6).
		// The election comes from the loaded elections list, as the search page already has it.
		getPollingPlaceByLatLonLookup: builder.query<IPollingPlace[], { electionId: number; lon: number; lat: number }>({
			queryFn: async ({ electionId, lon, lat }, { getState }) => {
				const loaded = await loadElectionPoints(getState() as RootState, electionId);
				if ('error' in loaded) {
					return loaded;
				}
				const { election, points } = loaded.data;

				const results = await Promise.all(
					findNearbyFeatures(points.features, lon, lat).map(({ feature }) =>
						fetchPollingPlaceFromCardFile(election, feature),
					),
				);

				// Any card that failed fails the search: "hit a snag", or "please reload" if the version was pruned.
				const pollingPlaces: IPollingPlace[] = [];
				for (const result of results) {
					if ('error' in result) {
						return result;
					}
					pollingPlaces.push(result.data);
				}
				return { data: pollingPlaces };
			},
		}),
		getPollingPlaceByUniqueDetailsLookup: builder.query<
			IPollingPlace,
			// Occasionally some elections will have no premises names on polling places
			{ electionId: number; name: string; premises: string | undefined; state: string }
		>({
			// A permalink resolves from the points file (doc 15 §4.2); no match, or several, is a 404 as before.
			queryFn: async ({ electionId, name, premises, state }, { getState }) => {
				const result = await loadElectionPoints(getState() as RootState, electionId);
				if ('error' in result) {
					return result;
				}

				const feature = findPollingPlaceByLookupTerms(result.data.points.features, { name, premises, state });
				if (feature === undefined) {
					return { error: NOT_FOUND };
				}
				return fetchPollingPlaceFromCardFile(result.data.election, feature);
			},
		}),
		getPollingPlaceByIdsLookup: builder.query<IPollingPlace[], { electionId: number; pollingPlaceIds: number[] }>({
			// Up to 20 booths from the points file, with their cards. Any card file failing fails the search.
			queryFn: async ({ electionId, pollingPlaceIds }, { getState }) => {
				const result = await loadElectionPoints(getState() as RootState, electionId);
				if ('error' in result) {
					return result;
				}

				const features = findPollingPlacesByIds(result.data.points.features, pollingPlaceIds);
				const cards = await Promise.all(
					features.map((feature) => fetchPollingPlaceFromCardFile(result.data.election, feature)),
				);
				const failed = cards.find((card) => 'error' in card);
				if (failed !== undefined) {
					return failed;
				}
				return { data: cards.map((card) => (card as { data: IPollingPlace }).data) };
			},
		}),
		// The booth a stall is at, for the stall links in emails. Gives the points file's details, which are
		// all a booth permalink needs. A stall that isn't in the stalls file is a 404.
		getPollingPlaceByStallIdLookup: builder.query<
			PublishedPointFeature['properties'],
			{ electionId: number; stallId: string }
		>({
			queryFn: async ({ electionId, stallId }, { getState, signal }) => {
				const loaded = await loadElectionPoints(getState() as RootState, electionId);
				if ('error' in loaded) {
					return loaded;
				}
				const { election, points } = loaded.data;

				const stalls = await fetchPublishedJSON<PublishedStallsFile>(election.files.stalls, signal);
				if ('error' in stalls) {
					return { error: toPointsFileError(stalls.error) };
				}

				const feature = points.features.find((f) => f.id === stalls.data[stallId]);
				return feature === undefined ? { error: NOT_FOUND } : { data: feature.properties };
			},
		}),
	}),
});

export const {
	useGetPollingPlaceByLatLonLookupQuery,
	useGetPollingPlaceByUniqueDetailsLookupQuery,
	useGetPollingPlaceByIdsLookupQuery,
	useGetPollingPlaceByStallIdLookupQuery,
} = pollingPlacesApi;
