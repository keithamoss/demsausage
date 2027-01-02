import { configureStore } from '@reduxjs/toolkit';
import { renderToString } from 'react-dom/server';
import { Provider } from 'react-redux';
import { MemoryRouter } from 'react-router-dom';
import { afterAll, describe, expect, it, vi } from 'vitest';

// The forms only show once a stall loads, and their icons need a DOM.
vi.mock('../../stalls/stallOwnerForm', () => ({ default: () => null }));
vi.mock('../../stalls/stallTipOffForm', () => ({ default: () => null }));

// The page reads the stall id, token and signature from the URL, and utils.ts touches `window` when it loads.
const EDIT_URL = 'https://democracysausage.org/edit-stall/nsw_2027/?stall_id=12&token=tok&signature=sig';
vi.stubEnv('VITE_API_BASE_URL', 'https://backend.democracysausage.org/api');
vi.stubGlobal('window', { location: { href: EDIT_URL, pathname: '/edit-stall/nsw_2027/', search: '' } });
const { api } = await import('../../../app/services/api');
const { stallsApi } = await import('../../../app/services/stalls');
const { default: EditStallStallEditorForm } = await import('./editStallStallEditorForm');

afterAll(() => vi.unstubAllGlobals());

/**
 * Render the edit page after the stall request has answered with `status`.
 *
 * @param status - Django's status for the stall request.
 * @returns The page's HTML.
 */
async function renderAfterStallResponse(status: number) {
	vi.stubGlobal(
		'fetch',
		vi.fn(async () => new Response('{"detail":"x"}', { status })),
	);
	const store = configureStore({
		reducer: { [api.reducerPath]: api.reducer },
		middleware: (getDefaultMiddleware) => getDefaultMiddleware().concat(api.middleware),
	});
	await store.dispatch(stallsApi.endpoints.getStall.initiate({ stallId: 12, token: 'tok', signature: 'sig' }));

	return renderToString(
		<Provider store={store}>
			<MemoryRouter>
				<EditStallStallEditorForm />
			</MemoryRouter>
		</Provider>,
	);
}

describe('EditStallStallEditorForm', () => {
	it("says the link has expired or isn't valid when Django refuses the token", async () => {
		expect(await renderAfterStallResponse(403)).toContain('This link has expired or isn&#x27;t valid');
	});

	it.each([500, 404])('offers another try and an email when the stall fails to load (%i)', async (status) => {
		const html = await renderAfterStallResponse(status);

		expect(html).toContain('We can&#x27;t open your stall right now');
		expect(html).toContain('Try again');
		expect(html).toContain('href="mailto:help@democracysausage.org?subject=Changes%20to%20stall%2012&amp;');
	});
});
