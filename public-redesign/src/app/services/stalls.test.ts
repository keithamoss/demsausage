import { configureStore } from '@reduxjs/toolkit';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

// B8 (round 148): the stall endpoints are the site's only writes. They go cross-origin to `backend.` and must
// never send cookies there (doc 15 §6.0).
const WRITE_BASE = 'https://staging-backend.democracysausage.org/api';

// api.ts reads the base URL when it loads, and utils.ts touches `window` when it loads, so set both up first.
vi.stubEnv('VITE_API_BASE_URL', WRITE_BASE);
vi.stubGlobal('window', { location: { pathname: '/', search: '' } });
const { api } = await import('./api');
const { stallsApi, StallSubmitterType, StallStatus } = await import('./stalls');

const makeStore = () =>
	configureStore({
		reducer: { [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});

const fetchMock = vi.fn<typeof fetch>();

/** The one request the endpoint made. */
const sentRequest = () => {
	expect(fetchMock).toHaveBeenCalledTimes(1);
	return fetchMock.mock.calls[0][0] as Request;
};

beforeAll(() => vi.stubGlobal('fetch', fetchMock));
afterAll(() => vi.unstubAllGlobals());
beforeEach(() => {
	fetchMock.mockReset();
	fetchMock.mockResolvedValue(new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } }));
});

const stall = {
	election: 901,
	polling_place: 1,
	submitter_type: StallSubmitterType.Owner,
	noms: { bbq: true },
	email: 'owner@example.com',
	name: 'Test sizzle',
	description: 'A test stall',
};

describe('stall endpoints', () => {
	it('submits a stall to backend. without credentials', async () => {
		await makeStore().dispatch(stallsApi.endpoints.addStall.initiate(stall));

		const request = sentRequest();
		expect(request.method).toBe('POST');
		expect(request.url).toBe(`${WRITE_BASE}/0.1/stalls/`);
		expect(request.credentials).toBe('same-origin');
	});

	it('loads a stall for the edit page from backend. without credentials', async () => {
		await makeStore().dispatch(
			stallsApi.endpoints.getStall.initiate({ stallId: '01JAAAAAAAAAAAAAAAAAAAAAAA', token: 'tok', signature: 'sig' }),
		);

		const request = sentRequest();
		expect(request.method).toBe('GET');
		expect(request.url).toBe(`${WRITE_BASE}/0.1/stalls/01JAAAAAAAAAAAAAAAAAAAAAAA/?token=tok&signature=sig`);
		expect(request.credentials).toBe('same-origin');
	});

	it('resubmits a stall to backend. without credentials', async () => {
		await makeStore().dispatch(
			stallsApi.endpoints.updateStallWithCredentials.initiate({
				...stall,
				id: 12,
				polling_place: null,
				status: StallStatus.Pending,
				tipoff_source_other: '',
				token: 'tok',
				signature: 'sig',
			}),
		);

		const request = sentRequest();
		expect(request.method).toBe('PATCH');
		expect(request.url).toBe(`${WRITE_BASE}/0.1/stalls/12/update_and_resubmit/`);
		expect(request.credentials).toBe('same-origin');
	});
});
