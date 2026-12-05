import { type Middleware, type MiddlewareAPI, isAction, isRejected } from '@reduxjs/toolkit';
import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';
import Cookies from 'js-cookie';
import { getAPIBaseURL, isDevelopment } from '../utils';
import { reportRtkQueryRejectedAction } from './rtkQueryErrorReporting';

export const api = createApi({
	baseQuery: fetchBaseQuery({
		baseUrl: `${getAPIBaseURL()}/0.1/`,
		// Round 148: the stall writes go cross-origin to `backend.`. 'same-origin' (fetch's default, set here so it
		// stays that way) sends no cookies there, so public writes carry no session and need no CSRF token
		// (doc 15 §6.0). Django's CORS_ALLOW_CREDENTIALS doesn't matter for these requests.
		credentials: 'same-origin',
		prepareHeaders: (headers) => {
			const token = Cookies.get('csrftoken');
			if (token) {
				// https://docs.djangoproject.com/en/4.2/howto/csrf/
				// deepcode ignore WrongCsrfTokenHeader: <please specify a reason of ignoring this>
				headers.set('X-CSRFToken', token);
			}

			return headers;
		},
	}),
	endpoints: () => ({}),
	/**
	 * Tag types must be defined in the original API definition
	 * for any tags that would be provided by injected endpoints
	 */
	tagTypes: ['Election'],
});

// Global API error handling
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export const rtkQueryErrorLogger: Middleware = (_api: MiddlewareAPI) => (next) => (action) => {
	// c.f. https://github.com/reduxjs/redux-toolkit/issues/331
	if (isRejected(action) && isAction(action) === true) {
		if (isDevelopment() === true) {
			// eslint-disable-next-line no-console
			console.error(
				// This broke in the RTK Query 2.0 upgrade because action.payload is now always Unknown
				// eslint-disable-next-line @typescript-eslint/restrict-template-expressions, @typescript-eslint/no-unsafe-member-access
				// `${action.error.message} [${action.payload.originalStatus}: ${action.payload.status}] for ${action.type}`,
				// action,
				`${action.error.message} [${action.meta.requestStatus}] for ${action.type}`,
				action,
			);
		} else {
			reportRtkQueryRejectedAction(action);
		}
	}

	// eslint-disable-next-line @typescript-eslint/no-unsafe-return
	return next(action);
};
