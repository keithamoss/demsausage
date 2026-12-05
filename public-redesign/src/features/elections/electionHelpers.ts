import { orderBy } from 'lodash-es';
import { DateTime } from 'luxon';
import { View } from 'ol';
import { Polygon } from 'ol/geom';
import type { Election } from '../../app/services/elections';
import type { PublishedUpcomingElection } from '../../app/services/publishedDataTypes';
import { getStandardViewPadding } from '../map/mapHelpers';

// Round 129: one "open" rule, the same as Django's `is_election_open()` (doc 15 §5.3, A26).
// Perth is the latest time zone, used for a federal booth whose state we don't know, so nothing closes early.
const PERTH = 'Australia/Perth';

const STATE_TIME_ZONES: Record<string, string> = {
	NSW: 'Australia/Sydney',
	VIC: 'Australia/Melbourne',
	QLD: 'Australia/Brisbane',
	WA: PERTH,
	SA: 'Australia/Adelaide',
	TAS: 'Australia/Hobart',
	ACT: 'Australia/Sydney',
	NT: 'Australia/Darwin',
};

/**
 * Whether an election still accepts submissions and edits: it's open until the end of polling day in its
 * state's time zone. Federal elections use the booth's state; with no recognised state they use Perth.
 * `shared/test-vectors/election_open.json` pins this rule for Django and the site.
 *
 * @param pollingDay - The polling date, `YYYY-MM-DD`.
 * @param jurisdiction - The election's jurisdiction, such as `nsw`, or `aus` for federal.
 * @param state - The booth's state, such as `NSW`; only used for federal elections.
 * @param now - The time to check at; defaults to now.
 * @returns True while the election is open.
 *
 * @example
 * isElectionOpen('2027-03-27', 'nsw', null, DateTime.fromISO('2027-03-27T12:59:00Z')); // true: 23:59 in Sydney
 * isElectionOpen('2027-03-27', 'nsw', null, DateTime.fromISO('2027-03-27T13:01:00Z')); // false: 00:01 the next day
 */
export const isElectionOpen = (
	pollingDay: string,
	jurisdiction: string,
	state: string | null = null,
	now: DateTime = DateTime.utc(),
) => {
	const zoneKey = jurisdiction === 'aus' ? (state ?? '') : jurisdiction.toUpperCase();
	const timeZone = STATE_TIME_ZONES[zoneKey] ?? PERTH;

	return now.setZone(timeZone).toFormat('yyyy-MM-dd') <= pollingDay;
};

/**
 * Whether the site should accept submissions and edits for an election, by the "open" rule.
 *
 * @param election - The election.
 * @param state - The booth's state, if known; federal elections use it to pick the time zone.
 * @returns True while the election is open (or on `/debug/?live=true`, for testing the UI).
 */
export const isElectionLive = (election: Election, state: string | null = null) => {
	if (window.location.pathname === '/debug/' && window.location.search === '?live=true') {
		return true;
	}

	return isElectionOpen(election.election_day, election.jurisdiction, state);
};

/**
 * Pick the upcoming elections to show: those still open with polling day within the next 12 weeks,
 * latest first, as `elections/upcoming/` did (rounds 129-130). The file lists every future hidden election.
 *
 * @param elections - The entries in the upcoming file.
 * @param now - The time to check at; defaults to now.
 * @returns The elections to show.
 */
export const getUpcomingElectionsToShow = (elections: PublishedUpcomingElection[], now: DateTime = DateTime.utc()) => {
	// Today's endpoint compared election_day, saved as midnight Perth on polling day, with now plus 12 weeks.
	const latest = now.plus({ weeks: 12 });

	return orderBy(
		elections.filter(
			(e) =>
				isElectionOpen(e.polling_day, e.jurisdiction, null, now) &&
				DateTime.fromISO(e.polling_day, { zone: PERTH }) <= latest,
		),
		(e) => e.polling_day,
		['desc'],
	);
};

export const isItElectionDay = (election: Election) =>
	new Date().toDateString() === new Date(election.election_day).toDateString();

export const isItTimeForElectionDaySpecialTipOffs = (election: Election) => {
	const now = new Date();

	// Warn users about early RCOS and Run Out tip-offs until 09:30 on election day in the user's local timezone
	return (
		isItElectionDay(election) === true && ((now.getHours() >= 9 && now.getMinutes() >= 30) || now.getHours() >= 10)
	);
};

export function getDefaultElection(elections: Election[]) {
	let defaultElection: Election | undefined;

	// If there's a primary election, that's our first choice
	const primaryElection = elections.find((election: Election) => election.is_primary);

	if (primaryElection !== undefined) {
		defaultElection = primaryElection;
	} else {
		// Failing that, just the first active election
		const firstLiveElection = elections.find((election: Election) => isElectionLive(election));
		if (firstLiveElection !== undefined) {
			defaultElection = firstLiveElection;
		} else if (elections.length >= 1) {
			// If there are no active elections at all just grab the most recent one
			// eslint-disable-next-line prefer-destructuring
			defaultElection = elections[0];
		}
	}

	return defaultElection;
}

// Yeah, sorry. Replace with fields in the database if we ditch short_name in the longer term
// "South Australian Election 2018" => "South Australia"
export const getElectionKindaShortName = (election: Election) =>
	election.name
		.replace('Election ', '')
		.replace(/\s[0-9]{4}$/, '')
		.replace(/ian$/, 'ia')
		.replace(/\sBy-election$/, '');

// "South Australian Election 2018" => "South Australia 2018"
export const getElectionKindaNotSoShortName = (election: Election) =>
	election.name
		.replace('Election ', '')
		.replace(/ian\s/, 'ia ')
		.replace(/\sBy-election\s/, ' ');

// "SA 2018" => "SA"
export const getElectionVeryShortName = (election: Election) => {
	const veryShortName = election.short_name.replace(/\s[0-9]{4}$/, '');
	return veryShortName.length <= 3 ? veryShortName : veryShortName.slice(0, 3);
};

export const getViewForElection = (election: Election) => {
	// Determine the size of the map.
	// Fallback to the window if for some weird reason we can't get the size of the OpenLayers Map.
	// It won't be exatly the same size (because of the header), but it'll do.
	const olMapDOMRect = document.getElementById('openlayers-map')?.getBoundingClientRect();
	const size =
		olMapDOMRect !== undefined ? [olMapDOMRect.width, olMapDOMRect.height] : [window.innerWidth, window.innerHeight];

	const view = new View();
	const polygon = new Polygon(election.geom.coordinates).transform('EPSG:4326', 'EPSG:3857');

	view.fit(polygon.getExtent(), {
		size,
		padding: getStandardViewPadding(),
	});

	return view;
};
