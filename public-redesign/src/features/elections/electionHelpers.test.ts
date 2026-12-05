import { DateTime } from 'luxon';
import { describe, expect, it } from 'vitest';
import type { PublishedUpcomingElection, PublishedUpcomingElectionsFile } from '../../app/services/publishedDataTypes';
import upcoming from '../../test-fixtures/data/upcoming_elections.json';
import { getUpcomingElectionsToShow, isElectionOpen } from './electionHelpers';

interface ElectionOpenVector {
	polling_day: string;
	jurisdiction: string;
	state: string | null;
	now: string;
	open: boolean;
}

// The vectors live outside the package, shared with Django (A26). A glob keeps them out of the typecheck,
// which runs where only `public-redesign/` is mounted; the length check below fails if the file is missing.
const vectorFiles = import.meta.glob<ElectionOpenVector[]>('../../../../shared/test-vectors/election_open.json', {
	import: 'default',
	eager: true,
});
const vectors = Object.values(vectorFiles).flat();

const upcomingElections = upcoming as PublishedUpcomingElectionsFile;

describe('isElectionOpen', () => {
	it('loads the shared vectors', () => {
		expect(vectors.length).toBeGreaterThan(0);
	});

	it.each(vectors)('$jurisdiction $state on $polling_day at $now is open: $open', (vector) => {
		const now = DateTime.fromISO(vector.now, { zone: 'utc' });
		expect(isElectionOpen(vector.polling_day, vector.jurisdiction, vector.state, now)).toBe(vector.open);
	});
});

describe('getUpcomingElectionsToShow', () => {
	const at = (iso: string) => DateTime.fromISO(iso, { zone: 'utc' });
	const shownIds = (now: DateTime) => getUpcomingElectionsToShow(upcomingElections, now).map((e) => e.id);

	it('shows only elections with polling day in the next 12 weeks', () => {
		// The by-election (2027-05-08) is 10 weeks away; the federal election (2028-05-20) is over a year away.
		expect(shownIds(at('2027-03-01T00:00:00Z'))).toEqual([902]);
		expect(shownIds(at('2028-03-01T00:00:00Z'))).toEqual([903]);
	});

	it('shows an election from 12 weeks before polling day (midnight Perth)', () => {
		// 2027-05-08 00:00 in Perth is 2027-05-07T16:00Z; 12 weeks earlier is 2027-02-12T16:00Z.
		expect(shownIds(at('2027-02-12T15:59:00Z'))).toEqual([]);
		expect(shownIds(at('2027-02-12T16:00:00Z'))).toEqual([902]);
	});

	it('drops an election once it closes, even if the file still lists it', () => {
		// The by-election is in NSW: polling day ends at 2027-05-08T14:00Z (AEST).
		expect(shownIds(at('2027-05-08T13:59:00Z'))).toEqual([902]);
		expect(shownIds(at('2027-05-08T14:01:00Z'))).toEqual([]);
	});

	it('lists the latest polling day first', () => {
		const later: PublishedUpcomingElection = { id: 904, name: 'Later', polling_day: '2027-05-15', jurisdiction: 'vic' };
		const both = [...upcomingElections, later];
		expect(getUpcomingElectionsToShow(both, at('2027-03-01T00:00:00Z')).map((e) => e.id)).toEqual([904, 902]);
	});
});
