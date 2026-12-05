import { Alert, AlertTitle, Button } from '@mui/material';
import type { SerializedError } from '@reduxjs/toolkit';
import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';
import type React from 'react';
import { isCardFileVersionPruned } from '../../app/services/cardFiles';

interface Props {
	/** The lookup query's error. Nothing is shown while it's undefined. */
	error: FetchBaseQueryError | SerializedError | undefined;
	isFetching: boolean;
	/** The query's `refetch`, for Try again. */
	onTryAgain: () => void;
	/** The reload message's title, for a pruned data version. */
	prunedTitle: string;
	/** The snag message's text. */
	children: React.ReactNode;
}

/**
 * The error shown when a booth lookup fails (doc 15 §4.2): "please reload" with a Reload button if the tab's
 * data version has been pruned, otherwise today's "hit a snag" message with Try again (round 70).
 */
export default function PollingPlaceLoadError(props: Props) {
	const { error, isFetching, onTryAgain, prunedTitle, children } = props;

	if (error === undefined) {
		return null;
	}

	// The tab's data version has been pruned: only a reload gets the current one.
	if (isCardFileVersionPruned(error)) {
		return (
			<Alert
				severity="info"
				action={
					<Button color="inherit" size="small" onClick={() => window.location.reload()}>
						Reload
					</Button>
				}
			>
				<AlertTitle>{prunedTitle}</AlertTitle>
				Please reload the page to see it.
			</Alert>
		);
	}

	// Handles not found and all other types of error
	return (
		<Alert
			severity="error"
			action={
				<Button color="inherit" size="small" onClick={onTryAgain} disabled={isFetching}>
					Try again
				</Button>
			}
		>
			<AlertTitle>Sorry, we&lsquo;ve hit a snag.</AlertTitle>
			{children}
		</Alert>
	);
}
