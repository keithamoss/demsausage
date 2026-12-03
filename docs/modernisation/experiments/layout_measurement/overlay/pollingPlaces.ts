// Measurement overlay (doc 15 §4.4): replaces src/app/services/pollingPlaces.ts.
// layout 'today' sends the same requests as today; the other layouts answer from static files.
import { createEntityAdapter } from '@reduxjs/toolkit';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';
import { api } from './api';
import { lmByIds, lmIsStatic, lmLookup, lmNearby } from './lmCards';

export const pollingPlacesAdapter = createEntityAdapter<IPollingPlace>();

const initialState = pollingPlacesAdapter.getInitialState();
export { initialState as initialPollingPlacesState };

export const pollingPlacesApi = api.injectEndpoints({
	endpoints: (builder) => ({
		getPollingPlaceByLatLonLookup: builder.query<IPollingPlace[], { electionId: number; lon: number; lat: number }>({
			// biome-ignore lint/suspicious/noExplicitAny: overlay
			queryFn: ({ electionId, lon, lat }, { getState }, _extra, baseQuery): any =>
				lmIsStatic()
					? lmNearby(electionId, lon, lat, getState)
					: baseQuery({ url: 'polling_places/nearby/', params: { election_id: electionId, lonlat: `${lon},${lat}` } }),
		}),
		getPollingPlaceByUniqueDetailsLookup: builder.query<
			IPollingPlace,
			{ electionId: number; name: string; premises: string | undefined; state: string }
		>({
			// biome-ignore lint/suspicious/noExplicitAny: overlay
			queryFn: ({ electionId, name, premises, state }, { getState }, _extra, baseQuery): any =>
				lmIsStatic()
					? lmLookup(electionId, name, premises, state, getState)
					: baseQuery({ url: 'polling_places/lookup/', params: { election_id: electionId, name, premises, state } }),
		}),
		getPollingPlaceByIdsLookup: builder.query<IPollingPlace[], { electionId: number; pollingPlaceIds: number[] }>({
			// biome-ignore lint/suspicious/noExplicitAny: overlay
			queryFn: ({ electionId, pollingPlaceIds }, { getState }, _extra, baseQuery): any =>
				lmIsStatic()
					? lmByIds(electionId, pollingPlaceIds, getState)
					: baseQuery({ url: 'polling_places/search/', params: { election_id: electionId, ids: pollingPlaceIds } }),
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
