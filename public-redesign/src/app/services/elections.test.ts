import { configureStore } from '@reduxjs/toolkit';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { getDefaultElection } from '../../features/elections/electionHelpers';
import { selectAllElections } from '../../features/elections/electionsSlice';
import electionsFile from '../../test-fixtures/data/elections.json';
import type { RootState } from '../store';
import { api } from './api';
import { electionsApi } from './elections';

// The code under test reads `window.location` for its `/debug/?live=true` override; the tests run without a DOM.
vi.hoisted(() => {
	vi.stubGlobal('window', { location: { pathname: '/', search: '' } });
});

describe('getElections', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('opens the site on the most recent election between elections', async () => {
		// The file is ordered by id, which isn't date order, and none of these is primary or still open.
		const past = ['2022-05-21', '2025-05-03', '2019-05-18'].map((polling_day, i) => ({
			...electionsFile[0],
			id: i + 1,
			is_primary: false,
			polling_day,
		}));
		vi.stubGlobal(
			'fetch',
			vi.fn(async () => new Response(JSON.stringify(past))),
		);
		const store = configureStore({
			reducer: { [api.reducerPath]: api.reducer },
			middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
		});

		await store.dispatch(electionsApi.endpoints.getElections.initiate());

		const elections = selectAllElections(store.getState() as unknown as RootState);
		expect(getDefaultElection(elections)?.election_day).toBe('2025-05-03');
	});
});
