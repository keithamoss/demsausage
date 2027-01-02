import { Alert, AlertTitle, Button, Stack } from '@mui/material';
import { skipToken } from '@reduxjs/toolkit/query';
import React, { useCallback, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAppSelector } from '../../../app/hooks';
import { navigateToEditStallSubmitted } from '../../../app/routing/navigationHelpers/navigationHelpersEditStall';
import { getStringParamOrEmptyString } from '../../../app/routing/routingHelpers';
import type { Election } from '../../../app/services/elections';
import {
	type Stall,
	StallSubmitterType,
	useGetStallQuery,
	useUpdateStallWithCredentialsMutation,
} from '../../../app/services/stalls';
import { WholeScreenLoadingIndicator } from '../../../app/ui/wholeScreenLoadingIndicator';
import { selectActiveElections } from '../../elections/electionsSlice';
import { getStallChangesEmailLink, getStallEmailLink } from '../../stalls/stallEmail';
import StallNotSavedMessage from '../../stalls/stallNotSavedMessage';
import StallOwnerForm from '../../stalls/stallOwnerForm';
import StallTipOffForm from '../../stalls/stallTipOffForm';

function EntrypointLayer1() {
	const parsed = new URL(window.location.href);
	const stallId = Number.parseInt(parsed.searchParams.get('stall_id') || '');
	const token = parsed.searchParams.get('token');
	const signature = parsed.searchParams.get('signature');

	const {
		data: stall,
		isLoading: isGetStallLoading,
		isSuccess: isGetStallSuccessful,
		isError: isGetStallErrored,
		error,
		isFetching: isGetStallFetching,
		refetch: refetchStall,
	} = useGetStallQuery(
		Number.isNaN(stallId) === false && token !== null && signature !== null ? { stallId, token, signature } : skipToken,
	);

	if (isGetStallLoading === true) {
		return <WholeScreenLoadingIndicator />;
	}

	// 418 (I'm A Teapot) is the "This election is no longer active" error code - handle this with something that's a little more friendly than <ErrorElement />
	if (isGetStallErrored === true && error !== undefined && 'data' in error && error.status === 418) {
		return (
			<Alert severity="error">
				<AlertTitle>Sorry, we&lsquo;ve hit a snag</AlertTitle>
				This election is already over, so it&apos;s no longer posssible to edit this stall.
			</Alert>
		);
	}

	// 403: the link's token or signature doesn't match the stall, for example an old or mistyped link.
	if (isGetStallErrored === true && error !== undefined && 'status' in error && error.status === 403) {
		return (
			<Alert severity="error">
				<AlertTitle>This link has expired or isn&apos;t valid</AlertTitle>
				Please use the link from the most recent email we sent you about this stall.
			</Alert>
		);
	}

	if (isGetStallErrored === true || (isGetStallSuccessful === true && stall === undefined)) {
		return (
			<Alert severity="error">
				<AlertTitle>We can&apos;t open your stall right now</AlertTitle>
				Please try again in a few minutes. If it still doesn&apos;t work, email us your changes and we&apos;ll make them
				for you.
				<Stack direction="row" spacing={1} useFlexGap sx={{ mt: 2, flexWrap: 'wrap' }}>
					<Button onClick={refetchStall} loading={isGetStallFetching} size="small" variant="contained" color="error">
						Try again
					</Button>

					<Button href={getStallChangesEmailLink(stallId)} size="small" variant="outlined" color="error">
						Email us your changes
					</Button>
				</Stack>
			</Alert>
		);
	}

	if (stall !== undefined && token !== null && signature !== null) {
		return <EntrypointLayer2 stall={stall} token={token} signature={signature} />;
	}
}

interface EntrypointLayer2Props {
	stall: Stall;
	token: string;
	signature: string;
}

function EntrypointLayer2(props: EntrypointLayer2Props) {
	const { stall, token, signature } = props;

	const params = useParams();

	const urlElectionName = getStringParamOrEmptyString(params, 'election_name');
	const activeElections = useAppSelector((state) => selectActiveElections(state));
	const election = activeElections.find((e) => e.name_url_safe === urlElectionName);

	if (election === undefined) {
		return null;
	}

	return <EditStallStallEditorForm election={election} stall={stall} token={token} signature={signature} />;
}

interface Props {
	election: Election;
	stall: Stall;
	token: string;
	signature: string;
}

function EditStallStallEditorForm(props: Props) {
	const { election, stall, token, signature } = props;

	const params = useParams();
	const navigate = useNavigate();

	const [
		editStall,
		{
			isLoading: isEditingStallLoading,
			isSuccess: isEditingStallSuccessful,
			isError: isEditingStallErrored,
			originalArgs: submittedStall,
			reset: resetEditStall,
		},
	] = useUpdateStallWithCredentialsMutation();

	useEffect(() => {
		if (isEditingStallSuccessful === true) {
			navigateToEditStallSubmitted(params, navigate);
		}
	}, [isEditingStallSuccessful, navigate, params]);

	const onDoneEditing = useCallback(
		(stall: Stall) => {
			// Exclude location_info — stalls created before polling places were loaded may have a
			// non-null location_info, which the backend rejects on edit for polling_places_loaded elections.
			// Elections without polling places loaded still require it to be sent.
			if (election.polling_places_loaded === true) {
				const { location_info: _location_info, ...stallData } = stall;
				editStall({ ...stallData, token, signature });
			} else {
				editStall({ ...stall, token, signature });
			}
		},
		[editStall, election.polling_places_loaded, signature, token],
	);

	return (
		<React.Fragment>
			{isEditingStallErrored === true && submittedStall !== undefined && (
				<StallNotSavedMessage
					title="Sorry, we couldn't save your changes"
					message="Nothing you've typed has been lost. Please try again in a few minutes. If it still doesn't work, email us your changes and we'll make them for you."
					emailButtonLabel="Email us your changes"
					emailLink={getStallEmailLink({
						electionName: election.name,
						pollingPlace: stall.polling_place ?? stall.location_info,
						stall: submittedStall,
						stallId: stall.id,
						submitterType: stall.submitter_type,
					})}
					onClose={resetEditStall}
				/>
			)}

			{stall.submitter_type === StallSubmitterType.Owner && (
				<StallOwnerForm
					stall={stall}
					election={election}
					isStallSaving={isEditingStallLoading}
					onDoneEditing={onDoneEditing}
				/>
			)}

			{stall.submitter_type === StallSubmitterType.TipOff && (
				<StallTipOffForm
					election={election}
					stall={stall}
					isStallSaving={isEditingStallLoading}
					onDoneEditing={onDoneEditing}
				/>
			)}

			{(stall.submitter_type === StallSubmitterType.TipOffRunOut ||
				stall.submitter_type === StallSubmitterType.TipOffRedCrossOfShame) && (
				<Alert severity="warning">
					<AlertTitle>Sorry, we&lsquo;ve hit a snag</AlertTitle>
					Tip offs for a stall that&apos;ve run out of food, or polling places without stalls, can&apos;t be edited.
				</Alert>
			)}
		</React.Fragment>
	);
}

export default EntrypointLayer1;
