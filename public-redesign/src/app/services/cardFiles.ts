// The card file loader (doc 15 §4.2, round 133): a cache of card files by URL, with no queue, priority or
// concurrency limit. A view needs a handful of small files, and HTTP/2 fetches them in parallel.
import type { SerializedError } from '@reduxjs/toolkit';
import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';
import * as Sentry from '@sentry/browser';
import type { IPollingPlace } from '../../features/pollingPlaces/pollingPlacesInterfaces';
import { fetchPublishedJSON, getCardFileURL } from './publishedData';
import type { PublishedCardFile, PublishedElection, PublishedPointFeature } from './publishedDataTypes';

// The `error` of the RTK Query error for a card file that failed after its retries. The loader has already
// sent it to Sentry, so the error middleware skips it.
export const CARD_FILE_ERROR = 'CARD_FILE_ERROR';

// The waits before the two retries.
const RETRY_DELAYS_MS = [500, 1500];

/** A card file that still failed after its retries. */
export class CardFileError extends Error {
	constructor(
		readonly url: string,
		readonly status: number | string,
	) {
		super(`Card file failed [${status}]: ${url}`);
		this.name = 'CardFileError';
	}

	/**
	 * Whether the tab's version folder has been pruned (round 134). Card URLs come from the tab's own
	 * `elections.json`, and every file in a version is written before that file, so a 404 means the
	 * version is gone and only a reload will help.
	 */
	get isVersionPruned() {
		return this.status === 404;
	}
}

// Each file's request, in flight or done. A failed one is dropped so Try again fetches it afresh.
const cardFiles = new Map<string, Promise<PublishedCardFile>>();

/**
 * Load a card file: the cached file, the request already in flight, or a new fetch.
 *
 * @param url - The card file's same-origin path, from `getCardFileURL()`.
 * @returns The card file. Rejects with a `CardFileError` after two retries, or at once on a 404.
 */
export function loadCardFile(url: string): Promise<PublishedCardFile> {
	let request = cardFiles.get(url);
	if (request === undefined) {
		const newRequest = fetchCardFile(url);
		newRequest.catch(() => {
			if (cardFiles.get(url) === newRequest) {
				cardFiles.delete(url);
			}
		});
		cardFiles.set(url, newRequest);
		request = newRequest;
	}
	return request;
}

/**
 * Start loading card files in the background, for the booths in view after the first draw or a pan or
 * zoom. Failures are already sent to Sentry by the loader, and a click on the booth tries again.
 *
 * @param urls - The card files' same-origin paths. Cached and in-flight files are skipped.
 */
export function prefetchCardFiles(urls: Iterable<string>) {
	for (const url of urls) {
		loadCardFile(url).catch(() => {});
	}
}

/**
 * Fetch a card file, retrying twice with a short backoff. A 404 isn't retried: the version was pruned.
 *
 * Round 137: Sentry gets an event on the first failure and another on the final one, each with the URL,
 * status and attempt number. Network failures (offline) aren't sent.
 */
async function fetchCardFile(url: string): Promise<PublishedCardFile> {
	for (let attempt = 1; ; attempt++) {
		const result = await fetchPublishedJSON<PublishedCardFile>(url);
		if ('data' in result) {
			return result.data;
		}

		const { status } = result.error;
		const isFinal = status === 404 || attempt > RETRY_DELAYS_MS.length;
		// Offline users and blocked connections aren't actionable, as in the RTK Query error middleware.
		if ((attempt === 1 || isFinal) && status !== 'FETCH_ERROR') {
			Sentry.captureMessage(`Card file failed [${status}]`, {
				level: isFinal ? 'error' : 'warning',
				fingerprint: ['card-file', String(status), isFinal ? 'final' : 'first'],
				extra: { url, status, attempt },
			});
		}

		if (isFinal) {
			throw new CardFileError(url, status);
		}

		await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS_MS[attempt - 1]));
	}
}

/**
 * Build a booth's card from its points-file feature and its card file, for the lookup `queryFn`s (B5, B6).
 *
 * @param election - The booth's election (its `files.cards` folder).
 * @param feature - The booth's feature from the points file.
 * @returns `{ data }` with the card, or, if the card file failed, `{ error }` with `error: CARD_FILE_ERROR`.
 *   `isCardFileVersionPruned()` tells the two failure messages apart.
 */
export async function fetchPollingPlaceFromCardFile(
	election: Pick<PublishedElection, 'files'>,
	feature: PublishedPointFeature,
): Promise<{ data: IPollingPlace } | { error: FetchBaseQueryError }> {
	try {
		const card = (await loadCardFile(getCardFileURL(election, feature.properties.cf)))[String(feature.id)];
		// Only possible if the feature and election come from different versions.
		if (card === undefined) {
			return { error: { status: 'CUSTOM_ERROR', error: CARD_FILE_ERROR, data: { isVersionPruned: false } } };
		}
		return { data: { id: feature.id, ...card } };
	} catch (err) {
		if (err instanceof CardFileError) {
			return {
				error: { status: 'CUSTOM_ERROR', error: CARD_FILE_ERROR, data: { isVersionPruned: err.isVersionPruned } },
			};
		}
		throw err;
	}
}

/**
 * Whether a query error means the tab's data version was pruned, so the user needs to reload (doc 15 §4.2).
 *
 * @param error - A query's `error`.
 * @returns True for a card file 404 from `fetchPollingPlaceFromCardFile()`.
 */
export const isCardFileVersionPruned = (error: FetchBaseQueryError | SerializedError | undefined) =>
	error !== undefined &&
	'status' in error &&
	error.status === 'CUSTOM_ERROR' &&
	error.error === CARD_FILE_ERROR &&
	(error.data as { isVersionPruned: boolean }).isVersionPruned;

/**
 * Whether a booth lookup's error means the tab's data version was pruned (doc 15 §4.2, round 134): a card
 * file 404, or a 404 on the points file. The lookups fetch only the tab's own version files, so any 404 means
 * the version is gone and only a reload will help.
 *
 * @param error - A booth lookup query's `error`.
 * @returns True if the user needs to reload.
 */
export const isDataVersionPruned = (error: FetchBaseQueryError | SerializedError | undefined) =>
	isCardFileVersionPruned(error) || (error !== undefined && 'status' in error && error.status === 404);
