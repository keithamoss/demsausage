import { renderToString } from 'react-dom/server';
import { HelmetProvider, type HelmetServerState } from 'react-helmet-async';
import { MemoryRouter } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import NotFound from './NotFound';

// The page encodes its background with `window.btoa`; the tests run in Node, without a DOM.
vi.stubGlobal('window', { btoa });

it('asks search engines not to index the "not found" page', () => {
	const context: { helmet?: HelmetServerState } = {};
	renderToString(
		<HelmetProvider context={context}>
			<MemoryRouter>
				<NotFound />
			</MemoryRouter>
		</HelmetProvider>,
	);

	expect(context.helmet?.meta.toString()).toMatch(/name="robots" content="noindex"/);
});
