import { renderToStaticMarkup } from 'react-dom/server';
import { Route, Routes } from 'react-router-dom';
import { StaticRouter } from 'react-router-dom/server';
import { describe, expect, it } from 'vitest';
import StallPermalinkEntrypoint from './stallPermalink';

/**
 * Render the stall permalink route at a URL.
 *
 * @param url - The path to render, for example `/nsw_2027/stalls/123/`.
 * @returns The rendered HTML.
 */
const renderAt = (url: string) =>
	renderToStaticMarkup(
		<StaticRouter location={url}>
			<Routes>
				<Route path="/:election_name/stalls/:stall_id/" element={<StallPermalinkEntrypoint />} />
			</Routes>
		</StaticRouter>,
	);

describe('StallPermalinkEntrypoint', () => {
	it.each(['/nsw_2027/stalls/123/', '/nsw_2027/stalls/not-a-number/'])(
		'tells the user the link no longer works and links to the election map (%s)',
		(url) => {
			const html = renderAt(url);

			expect(html).toContain('This link no longer works. Find the booth on the map.');
			expect(html).toContain('href="/nsw_2027/"');
		},
	);

	it('keeps the map link on this site when the election name decodes to a path', () => {
		expect(renderAt('/%2Fattacker.example/stalls/123/')).toContain('href="/%2Fattacker.example/"');
	});
});
