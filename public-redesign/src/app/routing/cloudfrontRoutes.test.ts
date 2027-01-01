import { describe, expect, it } from 'vitest';

// CloudFront only gives the site's page to addresses it knows, and keeps its own list of them in
// `infra/cloudfront-function/index.js`. A route missing from that list is a "not found" page for anyone
// who opens or reloads it. A glob, as the function is outside the package (see `electionHelpers.test.ts`).
const sources = import.meta.glob<string>(['./routes.tsx', '../../../../infra/cloudfront-function/index.js'], {
	query: '?raw',
	import: 'default',
	eager: true,
});
const routesSource = sources['./routes.tsx'];
const functionSource = sources['../../../../infra/cloudfront-function/index.js'];

/** Every full path in `routes.tsx`, leaving out the catch-all. */
const routePaths = [...routesSource.matchAll(/path: '(\/[^']*)'/g)].map(([, path]) => path);

/**
 * The addresses a route matches: one with its optional parts, and one without.
 *
 * @param path - A route's path, such as `/sausagelytics/:election_name?/`.
 * @returns For example `['/sausagelytics/x1/', '/sausagelytics/']`.
 */
const addresses = (path: string) => [
	path.replace(/\?/g, '').replace(/:\w+/g, 'x1'),
	path.replace(/[^/]+\?\//g, '').replace(/:\w+/g, 'x1'),
];

describe('the CloudFront Function', () => {
	const handler = new Function(
		`${functionSource
			.replace('${origin_header_name}', '"x-test"')
			.replace('${origin_header_value}', '"secret"')
			.replace('${routes}', '[]')}; return handler;`,
	)();

	it('finds the routes', () => {
		expect(routePaths).toContain('/:election_name/search/');
	});

	it.each([...new Set(routePaths.flatMap(addresses))])('serves the site at %s', (uri) => {
		const request = { method: 'GET', uri, querystring: {}, headers: { 'x-test': { value: 'secret' } } };

		expect(handler({ request }).uri).toBe('/index.html');
	});
});
