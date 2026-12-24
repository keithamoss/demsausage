// Swaps the Mapbox raster base map for OpenFreeMap vector tiles in a throwaway copy of public-redesign.
// Usage: node apply.mjs APP_DIR STYLE_JSON   (then: pnpm add ol-mapbox-style@12.0.0)
import { copyFileSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const [app, style] = process.argv.slice(2);
copyFileSync(style, join(app, 'public/ds-basemap.json'));
const p = join(app, 'src/features/map/openLayersMap/OpenLayersMap.tsx');
let s = readFileSync(p, 'utf8');
const start = s.indexOf('\tprivate getBasemap() {');
const end = s.indexOf('\trender() {');
if (start < 0 || end < 0) throw new Error('getBasemap not found');
s = `${s.slice(0, start)}\tprivate getBasemap() {
		// OpenFreeMap vector tiles (OpenMapTiles schema); attribution comes from the tile source.
		return [new MapboxVectorLayer({ styleUrl: '/ds-basemap.json', declutter: true })];
	}

${s.slice(end)}`;
s = s.replace("import XYZ from 'ol/source/XYZ';", "import { MapboxVectorLayer } from 'ol-mapbox-style';");
s = s.replace("import TileLayer from 'ol/layer/Tile';\n", '');
s = s.replace('import { getAPIBaseURL, getMapboxAPIKey } from', 'import { getAPIBaseURL } from');
writeFileSync(p, s);
console.log('openfreemap base map applied');
