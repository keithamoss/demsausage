export enum eAppEnv {
	DEVELOPMENT = 1,
	TEST = 2,
	PRODUCTION = 3,
}

export function getEnvironment(): eAppEnv {
	switch (import.meta.env.VITE_ENVIRONMENT) {
		case 'DEVELOPMENT':
			return eAppEnv.DEVELOPMENT;
		case 'TEST':
			return eAppEnv.TEST;
		case 'PRODUCTION':
			return eAppEnv.PRODUCTION;
	}
}

export function isDevelopment(): boolean {
	return getEnvironment() === eAppEnv.DEVELOPMENT;
}

export function getMapboxAPIKey(): string {
	return getEnvironment() === eAppEnv.DEVELOPMENT
		? import.meta.env.VITE_MAPBOX_API_KEY_DEV
		: import.meta.env.VITE_MAPBOX_API_KEY_PROD;
}

/**
 * The base URL for writes: Django on `backend.`, for example `https://backend.democracysausage.org/api` (round 148).
 * Only the stall endpoints use it once part B is done; reads come from same-origin `/data/` files.
 */
export function getAPIBaseURL(): string {
	return import.meta.env.VITE_API_BASE_URL;
}

export function getBaseURL(): string {
	return import.meta.env.VITE_SITE_BASE_URL;
}

// Map images stay on the public hostname, where the CloudFront Function rewrites them to the published
// images (doc 15 §4.5, A24). They're absolute because crawlers need an absolute og:image.

/**
 * The absolute URL of an election's national map image.
 *
 * @param electionId - The election's id.
 * @returns For example `https://democracysausage.org/api/0.1/map_image/58/`.
 */
export const getMapImageURL = (electionId: number) => `${getBaseURL()}/api/0.1/map_image/${electionId}/`;

/**
 * The absolute URL of the primary election's map image.
 *
 * @returns For example `https://democracysausage.org/api/0.1/current_map_image/`.
 */
export const getCurrentMapImageURL = () => `${getBaseURL()}/api/0.1/current_map_image/`;

// eslint-disable-next-line @typescript-eslint/ban-ts-comment
// @ts-ignore-next-line
export const isIE11 = !!window.MSInputMethodContext && !!document.documentMode;

// http://stackoverflow.com/questions/14484787/wrap-text-in-javascript
export function stringDivider(str: string, width: number, spaceReplacer: string, replaceCount = 0): [string, number] {
	if (str.length > width) {
		let p = width;
		while (p > 0 && str[p] !== ' ' && str[p] !== '-') {
			p -= 1;
		}
		if (p > 0) {
			let left: string;
			if (str.substring(p, p + 1) === '-') {
				left = str.substring(0, p + 1);
			} else {
				left = str.substring(0, p);
			}
			const right = str.substring(p + 1);
			// biome-ignore lint/style/noParameterAssign: <explanation>
			replaceCount += 1;
			const [newText, newReplaceCount] = stringDivider(right, width, spaceReplacer, replaceCount);
			return [left + spaceReplacer + newText, newReplaceCount];
		}
	}
	return [str, replaceCount];
}

export const getCSVStringsAsFloats = (s: string) => {
	if (s.length === 0) {
		return [];
	}

	const arrayOfStrings = s.includes(',') ? s.split(',') : [s];
	return arrayOfStrings.map((v) => Number.parseFloat(v)).filter((v) => Number.isNaN(v) === false);
};

// https://phuoc.ng/collection/clipboard/check-if-the-clipboard-api-is-supported/
export const isClipboardApiSupported = () => !!navigator.clipboard?.writeText;

// https://philna.sh/blog/2017/03/14/the-web-share-api/
export const isWebShareApiSupported = () => !!('canShare' in navigator && navigator.share);

export const enumFromStringValue = <T>(enm: { [s: string]: T }, value: string): T | undefined =>
	(Object.values(enm) as unknown as string[]).includes(value) ? (value as unknown as T) : undefined;

export const mergeTextualItemsWithOxfordComma = (items: string[]) => {
	if (items.length >= 3) {
		return `${items.slice(0, -1).join(', ')}, and ${items.pop()}`;
	}

	if (items.length === 2) {
		return items.join(' and ');
	}

	if (items.length === 1) {
		return items[0];
	}

	return '';
};

export const mergeJSXElementsItemsWithOxfordComma = (items: JSX.Element[]) => {
	if (items.length >= 3) {
		const newItems: (JSX.Element | string)[] = [];

		items.map((item, index) => {
			if (index < items.length - 1) {
				newItems.push(item);
				newItems.push(', ');
			}

			// Oxford comma, baby!
			if (index === items.length - 1) {
				newItems.push('and ');
				newItems.push(item);
			}
		});

		return newItems;
	}

	if (items.length === 2) {
		return [items[0], ' and ', items[1]];
	}

	if (items.length === 1) {
		return items;
	}

	return '';
};

export const pluralise = (word: string, count: number) => `${word}${count > 1 || count === 0 ? 's' : ''}`;
