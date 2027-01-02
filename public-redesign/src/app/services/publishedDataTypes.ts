// Types for the files Django publishes under /data/ (doc 15 §4.1, A14 and A15).
// Hand-written for NSW (round 124): the site and its data deploy together, so there's no format version.
import type {
	IGeoJSON,
	IMapPollingGeoJSONNoms,
	IPollingPlaceStall,
	PollingPlaceChanceOfSausage,
	PollingPlaceWheelchairAccess,
} from '../../features/pollingPlaces/pollingPlacesInterfaces';
import type { Election } from './elections';

/**
 * One election's entry in `/data/elections.json`, the manifest.
 *
 * Only non-hidden, non-test elections are listed. There's no submissions-open flag: the site works out
 * whether an election is open from `polling_day` and `jurisdiction` (doc 15 §5.3, round 129).
 */
export interface PublishedElection
	extends Pick<
		Election,
		| 'id'
		| 'name'
		| 'name_url_safe'
		| 'short_name'
		| 'geom'
		| 'is_primary'
		| 'is_federal'
		| 'is_state'
		| 'polling_places_loaded'
		| 'jurisdiction'
	> {
	/** The polling date in the election's own time zone, as `YYYY-MM-DD` (A26). */
	polling_day: string;
	/** The published data version, matching the number in `version_folder`. */
	published_version: number;
	/** When this version was published, as an ISO 8601 UTC datetime. */
	published_at: string;
	/** The full version folder name, `v{n}-{yyyymmddHHMMSS}`, for example `v143-20270116093012` (round 158). */
	version_folder: string;
	/** Same-origin paths of this version's files (round 51). */
	files: {
		/** The points file, for example `/data/58/v143-20270116093012/points.json`. */
		points: string;
		/** The folder holding the card files, ending in `/`. A booth's file is `{cards}{cf}.json`. */
		cards: string;
		/** The stats file (A16), for example `/data/58/v143-20270116093012/stats.json`; null when there are no stats. */
		stats: string | null;
		/** The booth of each stall that was ever approved, for stall links in emails. */
		stalls: string;
	};
	/** The election's national map image, a same-origin path such as `/api/0.1/map_image/58/` (A24). */
	map_image_url: string;
}

/** The whole `/data/elections.json` file, ordered by id. */
export type PublishedElectionsFile = PublishedElection[];

/**
 * One entry in `/data/upcoming_elections.json`: a future hidden, non-test election's public details.
 *
 * The file lists every such election; the site picks the ones within 12 weeks (rounds 129-130).
 */
export type PublishedUpcomingElection = Pick<PublishedElection, 'id' | 'name' | 'polling_day' | 'jurisdiction'>;

/** The whole `/data/upcoming_elections.json` file. */
export type PublishedUpcomingElectionsFile = PublishedUpcomingElection[];

/**
 * One booth in the points file: today's map properties (`/api/0.1/map/`) plus `cf`, the key of the
 * booth's card file (round 127). The booth's id is at the feature level, as today.
 */
export interface PublishedPointFeature {
	type: 'Feature';
	id: number;
	geometry: {
		type: 'Point';
		/** Longitude and latitude, rounded to 6 decimal places. */
		coordinates: [number, number];
	};
	properties: {
		noms: IMapPollingGeoJSONNoms | null;
		name: string;
		premises: string;
		state: string;
		ec_id: number | null;
		cf: string;
	};
}

/** The whole points file: a GeoJSON FeatureCollection of every published booth. */
export interface PublishedPointsFile {
	type: 'FeatureCollection';
	features: PublishedPointFeature[];
}

/** The whole stalls file: booth id by stall id (JSON keys are strings). */
export type PublishedStallsFile = Record<string, number>;

/** The stall fields a card shows. `stall.source` is never published (round 54). */
export type PublishedCardStall = Pick<
	IPollingPlaceStall,
	'noms' | 'name' | 'description' | 'opening_hours' | 'website'
>;

/** One booth's card: every field the card UI reads (doc 15 §4.1). */
export interface PublishedCard {
	name: string;
	premises: string;
	state: string;
	geom: IGeoJSON;
	address: string;
	divisions: string[];
	entrance_desc: string;
	booth_info: string;
	wheelchair_access: PollingPlaceWheelchairAccess;
	/** Always present, `""` when empty: the card reads its `.length` (`pollingPlaceCard.tsx`). */
	wheelchair_access_description: string;
	chance_of_sausage: PollingPlaceChanceOfSausage | null;
	has_approved_subs: boolean;
	stall: PublishedCardStall | null;
}

/** One card file: about 100 booths in Hilbert-curve order, keyed by booth id (JSON keys are strings). */
export type PublishedCardFile = Record<string, PublishedCard>;
