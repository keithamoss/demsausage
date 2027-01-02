import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';
import type { PublishedElection, PublishedPointsFile } from './publishedDataTypes';

// Same-origin paths of the files that aren't in a version folder (doc 15 §4.1, round 51).
export const ELECTIONS_FILE_URL = '/data/elections.json';
export const UPCOMING_ELECTIONS_FILE_URL = '/data/upcoming_elections.json';

/**
 * Build the path of a booth's card file.
 *
 * @param election - The booth's election, from `elections.json`.
 * @param cf - The card file key from the booth's points-file properties.
 * @returns The same-origin path, for example `/data/58/v143-20270116093012/cards/3.json`.
 */
export const getCardFileURL = (election: Pick<PublishedElection, 'files'>, cf: string) =>
	`${election.files.cards}${cf}.json`;

/**
 * Fetch and parse a published JSON file, for use in an RTK Query `queryFn`.
 *
 * Failures come back in RTK Query's `FetchBaseQueryError` shapes, the same as `fetchBaseQuery` gives
 * today's API calls, so the error middleware and the components handle them as before (doc 15 §4.2).
 * No credentials are sent: fetch's default is same-origin.
 *
 * @param url - A same-origin path, such as `ELECTIONS_FILE_URL` or an election's points file.
 * @param signal - RTK Query's abort signal, if any.
 * @returns `{ data }` on success, otherwise `{ error }`.
 *
 * @example
 * getElections: builder.query<PublishedElectionsFile, void>({
 *   queryFn: (_arg, { signal }) => fetchPublishedJSON<PublishedElectionsFile>(ELECTIONS_FILE_URL, signal),
 * }),
 */
export async function fetchPublishedJSON<T>(
	url: string,
	signal?: AbortSignal,
): Promise<{ data: T } | { error: FetchBaseQueryError }> {
	let response: Response;
	try {
		response = await fetch(url, { signal });
	} catch (err) {
		return { error: { status: 'FETCH_ERROR', error: String(err) } };
	}

	let text: string;
	try {
		text = await response.text();
	} catch (err) {
		return { error: { status: 'FETCH_ERROR', error: String(err) } };
	}

	if (!response.ok) {
		return { error: { status: response.status, data: text } };
	}

	try {
		return { data: JSON.parse(text) as T };
	} catch (err) {
		return { error: { status: 'PARSING_ERROR', originalStatus: response.status, data: text, error: String(err) } };
	}
}

// Each points file's request, in flight or done, so the map and nearby search share one fetch. A failed one
// is dropped so the next caller fetches it afresh.
const pointsFiles = new Map<string, Promise<{ data: PublishedPointsFile } | { error: FetchBaseQueryError }>>();

/**
 * Load an election's points file: the one already loaded, the request in flight, or a new fetch.
 *
 * The map draws from it, and nearby search (B6) reads it, including on the add-stall page, which has no map.
 * Version folders are immutable, so a loaded file never goes stale.
 *
 * @param url - The election's `files.points` path.
 * @returns `{ data }` with the file, otherwise `{ error }`, as `fetchPublishedJSON()`.
 */
export function loadPointsFile(url: string): Promise<{ data: PublishedPointsFile } | { error: FetchBaseQueryError }> {
	let request = pointsFiles.get(url);
	if (request === undefined) {
		const newRequest = fetchPublishedJSON<PublishedPointsFile>(url);
		newRequest.then((result) => {
			if ('error' in result && pointsFiles.get(url) === newRequest) {
				pointsFiles.delete(url);
			}
		});
		pointsFiles.set(url, newRequest);
		request = newRequest;
	}
	return request;
}
