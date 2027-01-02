import * as Sentry from '@sentry/browser';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reportRtkQueryRejectedAction } from './rtkQueryErrorReporting';

vi.mock('@sentry/browser', () => ({ captureException: vi.fn() }));

/** A rejected query action, shaped like RTK Query's, for the given endpoint and arguments. */
const rejectedQuery = (endpointName: string, originalArgs: unknown) => ({
	type: 'api/executeQuery/rejected',
	meta: { requestId: 'request-1', arg: { endpointName, type: 'query', originalArgs } },
	error: { message: 'Rejected' },
	payload: { status: 403, data: 'Forbidden' },
});

/** The `extra` sent with the last Sentry exception. */
const lastExtra = () =>
	(vi.mocked(Sentry.captureException).mock.lastCall?.[1] as { extra?: Record<string, unknown> } | undefined)?.extra;

describe('reportRtkQueryRejectedAction', () => {
	afterEach(() => {
		vi.mocked(Sentry.captureException).mockClear();
	});

	it("never sends getStall's token and signature to Sentry", () => {
		reportRtkQueryRejectedAction(
			rejectedQuery('getStall', { stallId: 1, token: 'synthetic-token', signature: 'synthetic-signature' }),
		);

		expect(Sentry.captureException).toHaveBeenCalledOnce();
		expect(lastExtra()).not.toHaveProperty('originalArgs');
		expect(JSON.stringify(vi.mocked(Sentry.captureException).mock.lastCall)).not.toMatch(/synthetic-(token|signature)/);
	});

	it("keeps other queries' arguments for diagnosis", () => {
		reportRtkQueryRejectedAction(rejectedQuery('getPollingPlaceByUniqueDetailsLookup', { electionId: 1 }));

		expect(lastExtra()).toMatchObject({ originalArgs: { electionId: 1 } });
	});
});
