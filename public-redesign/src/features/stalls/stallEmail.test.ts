import { describe, expect, it, vi } from 'vitest';

// utils.ts touches `window` when it loads.
vi.stubGlobal('window', { location: { href: 'https://democracysausage.org/', pathname: '/', search: '' } });
const { StallSubmitterType, StallTipOffSource } = await import('../../app/services/stalls');
const { getStallChangesEmailLink, getStallEmailLink } = await import('./stallEmail');

/** Read a mailto: link the way an email app does. */
function openEmail(link: string) {
	const url = new URL(link);
	return {
		to: url.pathname,
		subject: url.searchParams.get('subject'),
		lines: url.searchParams.get('body')?.split('\r\n'),
	};
}

const pollingPlace = {
	id: 7,
	name: 'Smith Hill',
	premises: 'Smith Hill Primary School',
	address: '1 Example St',
	state: 'NSW',
};

describe('getStallEmailLink', () => {
	it('fills in everything a stall owner typed', () => {
		const link = getStallEmailLink({
			electionName: 'NSW Election 2027',
			pollingPlace,
			submitterType: StallSubmitterType.Owner,
			stall: {
				noms: { bbq: true, coffee: true, free_text: 'Curry & rice, 50% off' },
				email: 'owner+stall@example.com',
				name: 'P&C Sizzle',
				description: 'For the Year 7 camp\nand the band',
				opening_hours: '8AM - 2PM',
				website: 'https://example.com/?a=1&b=2',
			},
		});

		expect(openEmail(link)).toEqual({
			to: 'help@democracysausage.org',
			subject: 'New stall for NSW Election 2027',
			lines: [
				'Election: NSW Election 2027',
				'Polling place: Smith Hill Primary School, Smith Hill, 1 Example St, NSW',
				"What I'm reporting: A stall I am involved with",
				'Stall name: P&C Sizzle',
				'Description: For the Year 7 camp\nand the band',
				'Opening hours: 8AM - 2PM',
				'Website: https://example.com/?a=1&b=2',
				"What's on offer: Sausage sizzle, Coffee, Curry & rice, 50% off",
				'My email: owner+stall@example.com',
			],
		});
	});

	it('leaves out what a tip-off has no answer for', () => {
		const link = getStallEmailLink({
			electionName: 'NSW Election 2027',
			// Before the polling places are loaded, a stall has a location instead.
			pollingPlace: {
				name: 'Town Hall',
				address: '2 Example St',
				state: 'NSW',
				geom: { type: 'Point', coordinates: [151, -33] },
			},
			submitterType: StallSubmitterType.TipOffRedCrossOfShame,
			stall: {
				noms: { nothing: true },
				email: 'tip@example.com',
				tipoff_source: StallTipOffSource.Other,
				tipoff_source_other: 'I am standing here',
			},
		});

		expect(openEmail(link).lines).toEqual([
			'Election: NSW Election 2027',
			'Polling place: Town Hall, 2 Example St, NSW',
			"What I'm reporting: A polling place with no stall",
			'Where I heard about it: I am standing here',
			'My email: tip@example.com',
		]);
	});

	it("says which stall is changing, by its number and never its link's secrets", () => {
		const link = getStallEmailLink({
			electionName: 'NSW Election 2027',
			pollingPlace,
			submitterType: StallSubmitterType.TipOff,
			stallId: 123,
			// The edit page submits these along with the form.
			stall: { noms: { cake: true }, email: 'tip@example.com', ...{ token: 'secret-token', signature: 'secret-sig' } },
		});

		expect(openEmail(link).subject).toBe('Changes to stall 123');
		expect(openEmail(link).lines).toContain('Stall number: 123');
		expect(link).not.toContain('secret');
	});
});

describe('getStallChangesEmailLink', () => {
	it('names the stall when its details never loaded', () => {
		const email = openEmail(getStallChangesEmailLink(123));

		expect(email.to).toBe('help@democracysausage.org');
		expect(email.subject).toBe('Changes to stall 123');
		expect(email.lines).toContain('Stall number: 123');
	});
});
