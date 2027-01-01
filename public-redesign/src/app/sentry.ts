import * as Sentry from '@sentry/react';
import { useEffect } from 'react';
import { createRoutesFromChildren, matchRoutes, useLocation, useNavigationType } from 'react-router-dom';

if ('VITE_SENTRY_DSN' in import.meta.env === false) {
	throw new Error('VITE_SENTRY_DSN not found');
}

export const sentryFeedback = Sentry.feedbackIntegration({
	autoInject: false,
	colorScheme: 'light',
});

export const sentryInit = () => {
	Sentry.init({
		dsn: import.meta.env.VITE_SENTRY_DSN,
		environment: `${import.meta.env.VITE_ENVIRONMENT}-PUBLIC`.toUpperCase(),
		// eslint-disable-next-line @typescript-eslint/ban-ts-comment
		// @ts-ignore
		site: import.meta.env.VITE_SENTRY_SITE_NAME,
		attachStacktrace: true,
		integrations: [
			Sentry.reactRouterV6BrowserTracingIntegration({
				useEffect,
				useLocation,
				useNavigationType,
				createRoutesFromChildren,
				matchRoutes,
				// stripBasename,
			}),
			sentryFeedback,
		],

		// Round 109: sample about 10-20% of page loads for performance and Web Vitals,
		// which the router's browser tracing integration reports with each page load.
		// Round 110: no Session Replay, because the add-stall forms hold names and emails.
		tracesSampleRate: 0.15,

		// Or however deep you want your Redux state context to be
		normalizeDepth: 10,

		beforeSend(event, hint) {
			// API failures are reported for diagnosis, but shouldn't prompt users for feedback.
			// Check both the original error and its tag in case the error has been transformed.
			const originalException = hint.originalException;
			const isRtkQueryError =
				(originalException instanceof Error && originalException.name === 'RTKQueryError') ||
				event.tags?.['rtk.endpoint'] !== undefined;

			if (event.exception && !isRtkQueryError) {
				Sentry.showReportDialog({ eventId: event.event_id });
			}

			return event;
		},
	});

	// eslint-disable-next-line @typescript-eslint/no-unsafe-return
	return Sentry.createReduxEnhancer({
		// Optionally pass options listed below
	});
};
