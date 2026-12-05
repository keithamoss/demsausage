import { createEntityAdapter } from '@reduxjs/toolkit';
import { selectElectionById } from '../../features/elections/electionsSlice';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';
import type { RootState } from '../store';
import { api } from './api';
import { fetchPollingPlaceFromCardFile } from './cardFiles';
import { findNearbyFeatures } from './nearby';
import { loadPointsFile } from './publishedData';

export const pollingPlacesAdapter = createEntityAdapter<IPollingPlace>();

const initialState = pollingPlacesAdapter.getInitialState();
export { initialState as initialPollingPlacesState };

export const pollingPlacesApi = api.injectEndpoints({
	endpoints: (builder) => ({
		// Nearby search, from the points file and the card files rather than `polling_places/nearby/` (B6).
		// The election comes from the loaded elections list, as the search page already has it.
		getPollingPlaceByLatLonLookup: builder.query<IPollingPlace[], { electionId: number; lon: number; lat: number }>({
			queryFn: async ({ electionId, lon, lat }, { getState }) => {
				const election = selectElectionById(getState() as RootState, electionId);
				const points = await loadPointsFile(election.files.points);
				if ('error' in points) {
					return points;
				}

				const results = await Promise.all(
					findNearbyFeatures(points.data.features, lon, lat).map(({ feature }) =>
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
