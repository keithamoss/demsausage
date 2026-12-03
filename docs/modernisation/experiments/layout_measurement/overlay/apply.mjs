// Applies the measurement overlay to a throwaway copy of public-redesign.
// Usage: node apply.mjs /path/to/copy-of-public-redesign
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const app = process.argv[2];
if (!app) throw new Error('usage: node apply.mjs APP_DIR');

copyFileSync(join(here, 'lmCards.ts'), join(app, 'src/app/services/lmCards.ts'));
copyFileSync(join(here, 'pollingPlaces.ts'), join(app, 'src/app/services/pollingPlaces.ts'));

const patch = (rel, pairs) => {
	const p = join(app, rel);
	let s = readFileSync(p, 'utf8');
	for (const [from, to] of pairs) {
		if (!s.includes(from)) throw new Error(`${rel}: not found: ${from.slice(0, 80)}`);
		s = s.replace(from, to);
	}
	writeFileSync(p, s);
};

const IMPORT_SVC = (depth) => `import { useEffect as lmUseEffect } from 'react';\nimport { lmMarkDone } from '${'../'.repeat(depth)}app/services/lmCards';\n`;
const done = (cond, deps) => `\n\tlmUseEffect(() => {\n\t\tif (${cond}) lmMarkDone();\n\t}, [${deps}]);\n`;

patch('src/features/map/openLayersMap/OpenLayersMap.tsx', [
	["import './OpenLayersMap.css';", "import './OpenLayersMap.css';\nimport { lmCap, lmStartBackground } from '../../../app/services/lmCards';"],
	['olMapRef.current = this.map;', 'olMapRef.current = this.map;\n\t\twindow.__lm_map = this.map;'],
	[
		'onMapDataLoaded(geojson);',
		'onMapDataLoaded(geojson);\n\t\t\twindow.__lm_points = performance.now();\n\t\t\tlmStartBackground(this.props.election.id, this.map, features);',
	],
	['if (features.length > 0) {\n\t\t\t\tonQueryMap(features.slice(0, 20));', 'if (features.length > 0) {\n\t\t\t\twindow.__lm_click = performance.now();\n\t\t\t\tonQueryMap(features.slice(0, lmCap()));'],
	[
		'const url = `${getAPIBaseURL()}/0.1/map/?election_id=${election.id}&s=${Date.now()}`;',
		'const url = window.__LM?.pointsUrl ?? `${getAPIBaseURL()}/0.1/map/?election_id=${election.id}&s=${Date.now()}`;',
	],
]);

patch('src/features/pollingPlaces/pollingPlaceCardDrawer.tsx', [
	["import React, { useCallback } from 'react';", `import React, { useCallback } from 'react';\n${IMPORT_SVC(2)}`],
	[
		'} = useGetPollingPlaceByUniqueDetailsLookupQuery({ electionId: election.id, name, premises, state });',
		'} = useGetPollingPlaceByUniqueDetailsLookupQuery({ electionId: election.id, name, premises, state });' +
			done('isSuccess && !isFetching && pollingPlace !== undefined', 'isSuccess, isFetching, pollingPlace'),
	],
]);

patch('src/features/search/searchByIds/searchByIdsStackComponent.tsx', [
	["import React, { useCallback } from 'react';", `import React, { useCallback } from 'react';\n${IMPORT_SVC(3)}`],
	[
		'\tconst onClickViewOnMap = useCallback(',
		done('pollingPlaceNearbyResultsFiltered !== undefined', 'pollingPlaceNearbyResultsFiltered') + '\tconst onClickViewOnMap = useCallback(',
	],
]);

patch('src/features/search/searchByAddressOrGPS/searchComponent.tsx', [
	["import { useCallback, useState } from 'react';", `import { useCallback, useState } from 'react';\n${IMPORT_SVC(3)}`],
	[
		'\tconst onClickViewOnMap = useCallback(',
		done('pollingPlaceNearbyResultsFiltered !== undefined', 'pollingPlaceNearbyResultsFiltered') + '\tconst onClickViewOnMap = useCallback(',
	],
]);

console.log('overlay applied');
