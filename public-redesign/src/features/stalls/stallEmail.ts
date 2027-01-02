import {
	type IStallLocationInfo,
	type StallFoodOptions,
	type StallNonFoodOptions,
	StallSubmitterType,
	type StallTipOffSource,
} from '../../app/services/stalls';
import type { IPollingPlaceStubForStalls } from '../pollingPlaces/pollingPlacesInterfaces';

const helpEmailAddress = 'help@democracysausage.org';

const foodLabels: Record<Exclude<keyof StallFoodOptions, 'free_text'>, string> = {
	bbq: 'Sausage sizzle',
	cake: 'Cake stall',
	vego: 'Savoury vegetarian options',
	halal: 'Halal options',
	bacon_and_eggs: 'Bacon and eggs',
	coffee: 'Coffee',
};

const reportLabels: Record<StallSubmitterType, string> = {
	[StallSubmitterType.Owner]: 'A stall I am involved with',
	[StallSubmitterType.TipOff]: 'A stall I saw or heard about',
	[StallSubmitterType.TipOffRunOut]: 'A stall that has run out of food',
	[StallSubmitterType.TipOffRedCrossOfShame]: 'A polling place with no stall',
};

/** What someone typed into any of the stall forms. */
interface StallFormValues {
	noms: StallFoodOptions & StallNonFoodOptions;
	email: string;
	name?: string;
	description?: string;
	opening_hours?: string;
	website?: string;
	tipoff_source?: StallTipOffSource;
	tipoff_source_other?: string;
}

interface StallEmail {
	submitterType: StallSubmitterType;
	electionName: string;
	pollingPlace?: IPollingPlaceStubForStalls | IStallLocationInfo | null;
	stall: StallFormValues;
	stallId?: number; // Only defined when editing a stall
}

const buildMailto = (subject: string, body: string) =>
	`mailto:${helpEmailAddress}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;

/** Turn `{ bbq: true, free_text: 'Curry' }` into `Sausage sizzle, Curry`. */
function describeFood(noms: StallFoodOptions) {
	const foods = Object.entries(foodLabels)
		.filter(([food]) => noms[food as keyof typeof foodLabels] === true)
		.map(([, label]) => label);
	return [...foods, noms.free_text].filter(Boolean).join(', ');
}

/**
 * A link that opens an email to us with everything from a stall form filled in,
 * for when the form can't be submitted. Empty fields are left out.
 */
export function getStallEmailLink({ electionName, pollingPlace, stall, stallId, submitterType }: StallEmail) {
	const place = pollingPlace && [
		'premises' in pollingPlace ? pollingPlace.premises : undefined,
		pollingPlace.name,
		pollingPlace.address,
		pollingPlace.state,
	];

	const fields: [string, string | undefined | null][] = [
		['Stall number', stallId?.toString()],
		['Election', electionName],
		['Polling place', place && [...new Set(place.filter(Boolean))].join(', ')],
		["What I'm reporting", reportLabels[submitterType]],
		['Stall name', stall.name],
		['Description', stall.description],
		['Opening hours', stall.opening_hours],
		['Website', stall.website],
		["What's on offer", describeFood(stall.noms)],
		['Where I heard about it', stall.tipoff_source_other || stall.tipoff_source],
		['My email', stall.email],
	];

	return buildMailto(
		stallId === undefined ? `New stall for ${electionName}` : `Changes to stall ${stallId}`,
		fields
			.filter(([, value]) => value)
			.map(([label, value]) => `${label}: ${value}`)
			.join('\r\n'),
	);
}

/** A link that opens an email to us about a stall whose edit page won't load. */
export const getStallChangesEmailLink = (stallId: number) =>
	buildMailto(`Changes to stall ${stallId}`, `Stall number: ${stallId}\r\n\r\nWhat I'd like to change:\r\n`);
