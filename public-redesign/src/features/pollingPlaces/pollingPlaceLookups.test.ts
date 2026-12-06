import { describe, expect, it } from 'vitest';
import type { PublishedPointFeature, PublishedPointsFile } from '../../app/services/publishedDataTypes';
import pointsFile from '../../test-fixtures/data/901/v3-20270320093000/points.json';
import { MAX_BY_IDS, findPollingPlaceByLookupTerms, findPollingPlacesByIds } from './pollingPlaceLookups';

const { features } = pointsFile as PublishedPointsFile;

const idOf = (feature: PublishedPointFeature | undefined) => feature?.id;

/**
 * Make a synthetic booth for cases the fixture election doesn't have.
 *
 * @param id - The booth's id.
 * @param properties - The properties to set.
 * @returns A points-file feature.
 */
const booth = (id: number, properties: Partial<PublishedPointFeature['properties']>): PublishedPointFeature => ({
	type: 'Feature',
	id,
	geometry: { type: 'Point', coordinates: [151, -33] },
	properties: { noms: null, name: '', premises: '', state: 'NSW', ec_id: null, cf: '0', ...properties },
});

describe('findPollingPlaceByLookupTerms', () => {
	it('finds a booth by name, premises and state, case-insensitively with _ as a space', () => {
		const terms = { name: 'harbourview_public_SCHOOL', premises: 'Harbourview_Public_School_Hall', state: 'nsw' };
		expect(idOf(findPollingPlaceByLookupTerms(features, terms))).toBe(5001);
	});

	it('matches on name and state alone when the permalink has no premises', () => {
		expect(idOf(findPollingPlaceByLookupTerms(features, { name: 'Seaside_Surf_Club', state: 'NSW' }))).toBe(5006);
	});

	it('finds nothing when several booths match', () => {
		// Two Wattle Creek Public School booths: only the premises tell them apart.
		expect(findPollingPlaceByLookupTerms(features, { name: 'Wattle_Creek_Public_School', state: 'NSW' })).toBe(
			undefined,
		);
		const terms = {
			name: 'Wattle_Creek_Public_School',
			premises: 'Wattle_Creek_Public_School_Annexe',
			state: 'NSW',
		};
		expect(idOf(findPollingPlaceByLookupTerms(features, terms))).toBe(5005);
	});

	it('finds nothing when the premises are wrong or no booth matches', () => {
		expect(
			findPollingPlaceByLookupTerms(features, { name: 'Seaside_Surf_Club', premises: 'Kiosk', state: 'NSW' }),
		).toBe(undefined);
		expect(findPollingPlaceByLookupTerms(features, { name: 'Seaside_Surf_Club', state: 'VIC' })).toBe(undefined);
		expect(findPollingPlaceByLookupTerms(features, {})).toBe(undefined);
	});

	it('tries a numeric ec_id first, then falls back to the name', () => {
		// The ec_id wins even when the name points elsewhere.
		expect(
			idOf(findPollingPlaceByLookupTerms(features, { ec_id: '10007', name: 'Seaside_Surf_Club', state: 'NSW' })),
		).toBe(5007);
		// A non-numeric or unknown ec_id falls through to the name.
		expect(
			idOf(findPollingPlaceByLookupTerms(features, { ec_id: 'abc', name: 'Seaside_Surf_Club', state: 'NSW' })),
		).toBe(5006);
		expect(
			idOf(findPollingPlaceByLookupTerms(features, { ec_id: '99999', name: 'Seaside_Surf_Club', state: 'NSW' })),
		).toBe(5006);
	});

	it('falls back to the name when an ec_id matches more than one booth', () => {
		const booths = [booth(1, { name: 'A', ec_id: 7 }), booth(2, { name: 'B', ec_id: 7 })];
		expect(findPollingPlaceByLookupTerms(booths, { ec_id: '7' })).toBe(undefined);
		expect(idOf(findPollingPlaceByLookupTerms(booths, { ec_id: '7', name: 'B', state: 'NSW' }))).toBe(2);
	});

	it("finds a booth from the URL A22's emails build", () => {
		// From A22's `test_mailgun.py`: the email links to
		// /nsw_2027/polling_places/St_Mary's_P%26C_%2F_Hall/Hall_A_(rear)/NSW/, and the router decodes each segment.
		const booths = [booth(1, { name: "St Mary's P&C / Hall", premises: 'Hall A (rear)' })];
		const terms = {
			name: decodeURIComponent("St_Mary's_P%26C_%2F_Hall"),
			premises: decodeURIComponent('Hall_A_(rear)'),
			state: 'NSW',
		};
		expect(idOf(findPollingPlaceByLookupTerms(booths, terms))).toBe(1);
	});
});

describe('findPollingPlacesByIds', () => {
	it('returns the booths found, leaving out unknown ids', () => {
		expect(findPollingPlacesByIds(features, [5006, 5001, 12345]).map(idOf)).toEqual([5001, 5006]);
	});

	it(`uses only the first ${MAX_BY_IDS} ids`, () => {
		const booths = Array.from({ length: 25 }, (_, i) => booth(i + 1, {}));
		const ids = booths.map((b) => b.id).reverse();
		expect(findPollingPlacesByIds(booths, ids).map(idOf)).toEqual(ids.slice(0, MAX_BY_IDS).reverse());
	});
});
