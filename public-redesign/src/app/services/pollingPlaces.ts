import { createEntityAdapter } from '@reduxjs/toolkit';
import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';
import { selectElectionById } from '../../features/elections/electionsSlice';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';
import type { RootState } from '../store';
import { api } from './api';
import { CARD_FILE_ERROR, fetchPollingPlaceFromCardFile } from './cardFiles';
import type { Election } from './elections';
import { findNearbyFeatures } from './nearby';
import { loadPointsFile } from './publishedData';
import type { PublishedPointsFile } from './publishedDataTypes';

export const pollingPlacesAdapter = createEntityAdapter<IPollingPlace>();

const initialState = pollingPlacesAdapter.getInitialState();
export { initialState as initialPollingPlacesState };

const NOT_FOUND: FetchBaseQueryError = { status: 404, data: 'Not found' };
// The error `isCardFileVersionPruned()` recognises, for a pruned points file.
const PRUNED: FetchBaseQueryError = { status: 'CUSTOM_ERROR', error: CARD_FILE_ERROR, data: { isVersionPruned: true } };

/**
 * The error to show for a points file that failed to load.
 *
 * The URL comes from the tab's own `elections.json`, so a 404 means its version was pruned, as for a card
 * file (round 134): the pruned-version error, so the reload message shows rather than Try again.
 *
 * @param error - The points file's error, from `loadPointsFile()`.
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
			query: ({ electionId, name, premises, state }) => ({
				url: 'polling_places/lookup/',
				params: { election_id: electionId, name, premises, state },
			}),
		}),
		getPollingPlaceByIdsLookup: builder.query<IPollingPlace[], { electionId: number; pollingPlaceIds: number[] }>({
			query: ({ electionId, pollingPlaceIds }) => ({
				url: 'polling_places/search/',
				params: { election_id: electionId, ids: pollingPlaceIds },
			}),
		}),
		getPollingPlaceByStallIdLookup: builder.query<IPollingPlace, number>({
			query: (stallId) => ({
				url: 'polling_places/stall_lookup/',
				params: { stall_id: stallId },
			}),
		}),
	}),
});

export const {
	useGetPollingPlaceByLatLonLookupQuery,
	useGetPollingPlaceByUniqueDetailsLookupQuery,
	useGetPollingPlaceByIdsLookupQuery,
	useGetPollingPlaceByStallIdLookupQuery,
} = pollingPlacesApi;
