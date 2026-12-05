import { sentryVitePlugin } from '@sentry/vite-plugin';
import react from '@vitejs/plugin-react-swc';
import { defineConfig, loadEnv } from 'vite';
import checker from 'vite-plugin-checker';
import svgr from 'vite-plugin-svgr';
import viteTsconfigPaths from 'vite-tsconfig-paths';

// https://vitejs.dev/config/
// https://docs.sentry.io/platforms/javascript/guides/react/sourcemaps/uploading/vite/
export default defineConfig(({ command, mode }) => {
	// Load env file based on `mode` in the current working directory.
	// Set the third parameter to '' to load all env regardless of the `VITE_` prefix.
	const env = loadEnv(mode, process.cwd(), '');
	const isTest = mode === 'test' || process.env.VITEST === 'true';
	const shouldEnableSentry = command === 'build' && !isTest;

	const plugins = [
		react(),
		svgr({
			svgrOptions: {
				ref: true,
			},
		}),
		viteTsconfigPaths(),
		checker({
			typescript: true,
		}),
	];

	if (shouldEnableSentry) {
		plugins.push(
			sentryVitePlugin({
				org: env.VITE_SENTRY_ORGANISATION_NAME,
				project: env.VITE_SENTRY_PROJECT_NAME,

				// Auth tokens can be obtained from https://sentry.io/settings/account/api/auth-tokens/
				// and need `project:releases` and `org:read` scopes
				authToken: env.VITE_SENTRY_AUTH_TOKEN,

				sourcemaps: {
					// Specify the directory containing build artifacts
					assets: './**',
					// Don't upload the source maps of dependencies
					ignore: ['./node_modules/**'],
				},
				telemetry: false,
			}),
		);
	}

	return {
		server: {
			allowedHosts: ["admin.test.democracysausage.org"]
		},
		build: {
			// The supported-browser floor (Vite 6's 'modules' default, written out).
			// The serverless public site's brotli delivery relies on it: doc 15, round 125.
			target: ['es2020', 'edge88', 'firefox78', 'chrome87', 'safari14'],
			outDir: 'build',
			sourcemap: true,
			rollupOptions: {
				output: {
					manualChunks(id: string) {
						// Creating a chunk for third-party packages
						if (id.includes('/node_modules/')) {
							return 'vendor';
						}
					},
				},
			},
		},
		plugins,
		// Resolve the randomly occuring error with "styled_default is not a function" from Popper.js
		// https://github.com/mui/material-ui/issues/36515
		// Solution found in:
		// https://github.com/mui/material-ui/issues/31835#issuecomment-1734474232
		// It only seems to need @mui/icons-material for some reason, but including the rest here
		// as that was part of the original solution.
		optimizeDeps: {
			include: [
				'@mui/material/Tooltip',
				'@mui/icons-material',
				// '@mui/material',
				// '@mui/system',
				// '@mui/x-date-pickers',
				// '@emotion/react',
				// '@emotion/styled',
			],
		},
		test: {
			environment: 'jsdom',
			globals: true,
			setupFiles: ['./src/test/setup.ts'],
		},
	};
});