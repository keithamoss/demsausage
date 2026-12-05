import { type EntityState, createEntityAdapter } from '@reduxjs/toolkit';
import { orderBy } from 'lodash-es';
import { getUpcomingElectionsToShow } from '../../features/elections/electionHelpers';
import type { jurisdictionCrests } from '../../features/icons/jurisdictionHelpers';
import { api } from './api';
import type { ISausagelyticsFederalStats, ISausagelyticsStateStats } from './electionsStats';
import { ELECTIONS_FILE_URL, UPCOMING_ELECTIONS_FILE_URL, fetchPublishedJSON } from './publishedData';
import type {
	PublishedElection,
	PublishedElectionsFile,
	PublishedUpcomingElection,
	PublishedUpcomingElectionsFile,
} from './publishedDataTypes';

export interface IGeoJSONPoylgon {
	type: string;
	coordinates: number[][][];
}

export interface Election {
	id: number;
	name: string;
	name_url_safe: string;
	short_name: string;
	geom: IGeoJSONPoylgon;
	/** Always false: `elections.json` lists only non-hidden elections. */
	is_hidden: boolean;
	is_primary: boolean;
	is_federal: boolean;
	is_state: boolean;
	/** The polling date, `YYYY-MM-DD` (`polling_day` in `elections.json`). */
	election_day: string;
	polling_places_loaded: boolean;
	jurisdiction: keyof typeof jurisdictionCrests;
	/** The published data version. */
	published_version: number;
	/** The version folder name, for example `v143-20270116093012`. */
	version_folder: string;
	/** Same-origin paths of this version's points, card and stats files; `stats` is null when there are none. */
	files: { points: string; cards: string; stats: string | null };
}

/**
 * Map an `elections.json` entry to the site's `Election` shape.
 *
 * @param entry - One election from `elections.json`.
 * @returns The election, with `polling_day` as `election_day`.
 */
export const toElection = ({ polling_day, published_at, map_image_url, ...entry }: PublishedElection): Election => ({
	...entry,
	election_day: polling_day,
	is_hidden: false,
});

export const electionsAdapter = createEntityAdapter<Election>();

const initialState = electionsAdapter.getInitialState();
export { initialState as initialElectionsState };

export const electionsApi = api.injectEndpoints({
	endpoints: (builder) => ({
		getElections: builder.query<EntityState<Election, number>, void>({
			// A failed load comes back as an RTK Query error, so the pages handle it as before (doc 15 §4.2).
			// The file is ordered by id; sort newest first, as `elections/public/` did, because
			// `getDefaultElection()` falls back to the first election.
			queryFn: async (_arg, { signal }) => {
				const result = await fetchPublishedJSON<PublishedElectionsFile>(ELECTIONS_FILE_URL, signal);
				if ('error' in result) {
					return result;
				}

				const elections = orderBy(result.data.map(toElection), (e) => e.election_day, ['desc']);
				return { data: electionsAdapter.setAll(initialState, elections) };
			},
			// Provides a list of `Elections` by `id`.
			// If any mutation is executed that `invalidate`s any of these tags, this query will re-run to be always up-to-date.
			// The `LIST` id is a "virtual id" we just made up to be able to invalidate this query specifically if a new `Elections` element was added.
			providesTags: (result) => [
				// Always invalidate the election list, so when errors occur we still force a refresh on the LIST
				{ type: 'Election', id: 'LIST' },
				...(result !== undefined ? result.ids.map((id) => ({ type: 'Election' as const, id })) : []),
			],
			// async onQueryStarted(arg, { dispatch, queryFulfilled }) {
			// 	const result = await queryFulfilled;
			// 	const defaultElection = getDefaultElection((Object.values(result.data.entities) as Election[]) || []);
			// 	dispatch(setActiveElectionId(defaultElection?.id));
			// },
		}),
		getUpcomingElections: builder.query<PublishedUpcomingElection[], void>({
			queryFn: async (_arg, { signal }) => {
				const result = await fetchPublishedJSON<PublishedUpcomingElectionsFile>(UPCOMING_ELECTIONS_FILE_URL, signal);
				return 'error' in result ? result : { data: getUpcomingElectionsToShow(result.data) };
			},
		}),
		// Takes the stats file path from the election's `files.stats` (A16); the page skips elections without one.
		getElectionStats: builder.query<ISausagelyticsFederalStats | ISausagelyticsStateStats, string>({
			queryFn: (statsURL, { signal }) =>
				fetchPublishedJSON<ISausagelyticsFederalStats | ISausagelyticsStateStats>(statsURL, signal),
		}),
		// addMap: builder.mutation<Map, Partial<Map>>({
		// 	query: (initialMap) => ({
		// 		url: 'maps/',
		// 		method: 'POST',
		// 		body: initialMap,
		// 	}),
		// 	// Invalidates all Map-type queries providing the `LIST` id - after all, depending of the sort order,
		// 	// that newly created map could show up in any lists.
		// 	invalidatesTags: [{ type: 'Map', id: 'LIST' }],
		// }),
		// updateMap: builder.mutation<Map, Partial<Map>>({
		// 	query: (map) => ({
		// 		// eslint-disable-next-line @typescript-eslint/restrict-template-expressions
		// 		url: `maps/${map.id}/`,
		// 		method: 'PUT',
		// 		body: map,
		// 	}),
		// 	// Invalidates all queries that subscribe to this Map `id` only.
		// 	// In this case, `getMap` will be re-run. `getMaps` *might*  rerun, if this id was under its results.
		// 	invalidatesTags: (result, error, { id }) => [{ type: 'Map', id }],
		// }),
		// patchMap: builder.mutation<Map, Partial<Map>>({
		// 	query: (map) => ({
		// 		// eslint-disable-next-line @typescript-eslint/restrict-template-expressions
		// 		url: `maps/${map.id}/`,
		// 		method: 'PATCH',
		// 		body: map,
		// 	}),
		// 	// Invalidates all queries that subscribe to this Map `id` only.
		// 	// In this case, `getMap` will be re-run. `getMaps` *might*  rerun, if this id was under its results.
		// 	invalidatesTags: (result, error, { id }) => [{ type: 'Map', id }],
		// }),
	}),
});

export const {
	useGetElectionsQuery,
	useGetUpcomingElectionsQuery,
	useGetElectionStatsQuery /*, useAddMapMutation, useUpdateMapMutation, usePatchMapMutation*/,
} = electionsApi;
