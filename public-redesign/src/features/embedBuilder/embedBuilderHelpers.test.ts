import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { toElection } from '../../app/services/elections';
import type { PublishedElectionsFile } from '../../app/services/publishedDataTypes';
import electionsFile from '../../test-fixtures/data/elections.json';
import { getEmbedStaticMapImageURL } from './embedBuilderHelpers';

// `utils.ts` reads `window` when it loads, and the tests run in Node.
vi.hoisted(() => vi.stubGlobal('window', {}));

describe('getEmbedStaticMapImageURL', () => {
	beforeEach(() => {
		vi.stubEnv('VITE_SITE_BASE_URL', 'https://example.org');
	});

	afterEach(() => {
		vi.unstubAllEnvs();
	});

	// The CloudFront Function only rewrites the paths the publisher lists (D5, A24), so the embed builder's
	// image link must be the one elections.json names.
	it('is the map image path elections.json lists, on the public hostname', () => {
		for (const entry of electionsFile as PublishedElectionsFile) {
			expect(getEmbedStaticMapImageURL(toElection(entry))).toBe(`https://example.org${entry.map_image_url}`);
		}
	});
});
