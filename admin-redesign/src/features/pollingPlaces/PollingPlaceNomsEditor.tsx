import { Alert, AlertTitle, styled } from '@mui/material';
import { useNotifications } from '@toolpad/core';
import { useCallback, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import ErrorElement from '../../ErrorElement';
import { useAppSelector } from '../../app/hooks';
import {
	navigateToPollingPlaceHistory,
	navigateToPollingPlaceSearch,
	navigateToPollingPlaceSearchResultsFromURLSearchTerm,
	navigateToPollingPlaceStalls,
} from '../../app/routing/navigationHelpers/navigationHelpersPollingPlace';
import { getIntegerParamOrUndefined, getStringParamOrUndefined } from '../../app/routing/routingHelpers';
import {
	useAddOrEditPollingBoothNomsMutation,
	useDeletePollingBoothNomsMutation,
	useGetPollingPlaceByIdLookupQuery,
} from '../../app/services/pollingPlaces';
import { WholeScreenLoadingIndicator } from '../../app/ui/wholeScreenLoadingIndicator';
import { selectAllElections } from '../elections/electionsSlice';
import PollingPlaceNomsEditorForm from './PollingPlaceNomsEditorForm';
import { getPollingPlaceNavTabs, getPollingPlaceSummaryCardForHeading } from './pollingPlaceHelpers';
import type { IPollingPlace, IPollingPlaceStallModifiableProps } from './pollingPlacesInterfaces';

const PageWrapper = styled('div')(({ theme }) => ({
	paddingTop: theme.spacing(2),
	paddingLeft: theme.spacing(2),
	paddingRight: theme.spacing(2),
}));

function EntrypointLayer1() {
	const params = useParams();

	const urlElectionName = getStringParamOrUndefined(params, 'election_name');
	const urlPollingPlaceId = getIntegerParamOrUndefined(params, 'polling_place_id');

	let electionId: number | undefined;
	const elections = useAppSelector(selectAllElections);

	if (urlElectionName !== undefined && urlElectionName !== '') {
		electionId = elections.find((e) => e.name_url_safe === urlElectionName)?.id;
	}

	if (electionId === undefined || urlPollingPlaceId === undefined) {
		return <ErrorElement />;
	}

	return <EntrypointLayer2 pollingPlaceId={urlPollingPlaceId} />;
}

interface PropsEntrypointLayer2 {
	pollingPlaceId: number;
}

function EntrypointLayer2(props: PropsEntrypointLayer2) {
	const { pollingPlaceId } = props;

	// Load from the admin route: the public search route leaves out `source`, and
	// the form sends `source` back, so loading from there would blank it (A9).
	const {
		data: pollingPlace,
		isLoading: isGetPollingPlaceLoading,
		isSuccess: isGetPollingPlaceSuccessful,
		isError: isGetPollingPlaceErrored,
		error,
	} = useGetPollingPlaceByIdLookupQuery(pollingPlaceId);

	if (isGetPollingPlaceLoading === true) {
		return <WholeScreenLoadingIndicator />;
	}

	if (isGetPollingPlaceErrored === true || (isGetPollingPlaceSuccessful === true && pollingPlace === undefined)) {
		return <ErrorElement />;
	}

	if (pollingPlace === undefined) {
		return <ErrorElement />;
	}

	return <PollingPlaceNomsEditor pollingPlace={pollingPlace} />;
}

interface Props {
	pollingPlace: IPollingPlace;
}

function PollingPlaceNomsEditor(props: Props) {
	const { pollingPlace } = props;

	const params = useParams();
	const navigate = useNavigate();

	const notifications = useNotifications();

	const urlSearchTerm = getStringParamOrUndefined(params, 'search_term');

	// ######################
	// Add / Edit Noms
	// ######################
	const [
		addOrEditPollingPlaceNoms,
		{
			isLoading: isAddingOrEditingPollingPlaceNomsLoading,
			isSuccess: isAddingOrEditingPollingPlaceNomsSuccessful,
			isError: isAddingOrEditingPollingPlaceNomsErrored,
		},
	] = useAddOrEditPollingBoothNomsMutation();

	useEffect(() => {
		if (isAddingOrEditingPollingPlaceNomsSuccessful === true) {
			notifications.show('Polling place stall updated', {
				severity: 'success',
				autoHideDuration: 3000,
			});

			navigateToPollingPlaceSearch(params, navigate);
		}
	}, [isAddingOrEditingPollingPlaceNomsSuccessful, notifications.show, navigate, params]);

	const onDoneCreatingOrEditing = useCallback(
		(pollingPlaceId: number, stall: Partial<IPollingPlaceStallModifiableProps>) => {
			addOrEditPollingPlaceNoms({ pollingPlaceId, stall });
		},
		[addOrEditPollingPlaceNoms],
	);
	// ######################
	// Add / Edit Noms (End)
	// ######################

	// ######################
	// Delete Noms
	// ######################
	const [
		deletePollingPlaceNoms,
		{
			isLoading: isDeletingPollingPlaceNomsLoading,
			isSuccess: isDeletingPollingPlaceNomsSuccessful,
			isError: isDeletingPollingPlaceNomsErrored,
		},
	] = useDeletePollingBoothNomsMutation();

	useEffect(() => {
		if (isDeletingPollingPlaceNomsSuccessful === true) {
			notifications.show('Polling place stall deleted', {
				severity: 'success',
				autoHideDuration: 3000,
			});

			navigateToPollingPlaceSearch(params, navigate);
		}
	}, [isDeletingPollingPlaceNomsSuccessful, notifications.show, navigate, params]);

	const onDelete = useCallback(
		(pollingPlaceId: number) => {
			deletePollingPlaceNoms(pollingPlaceId);
		},
		[deletePollingPlaceNoms],
	);
	// ######################
	// Delete Noms (End)
	// ######################

	// ######################
	// Navigation
	// ######################
	const onClickBack = useCallback(() => {
		// If the user came directly here from the "Search for a polling place", then we can safely
		// just send them back to land them on their search results screen.
		if (urlSearchTerm !== undefined) {
			navigateToPollingPlaceSearchResultsFromURLSearchTerm(params, navigate);
		} else {
			// However if we've not, e.g. if the user has navigated here directly using a link, then we can't
			// be sure where we'll end up, so best just to send the user back to the start of selecting a polling place.
			navigateToPollingPlaceSearch(params, navigate);
		}
	}, [urlSearchTerm, params, navigate]);

	const onClickGoToHistory = useCallback(() => {
		navigateToPollingPlaceHistory(params, navigate, pollingPlace);
	}, [params, navigate, pollingPlace]);

	const onClickGoToStalls = useCallback(() => {
		navigateToPollingPlaceStalls(params, navigate, pollingPlace);
	}, [params, navigate, pollingPlace]);

	const onTabChange = (event: React.SyntheticEvent, newValue: number) => {
		if (newValue === 1) {
			onClickGoToHistory();
		} else if (newValue === 2) {
			onClickGoToStalls();
		}
	};
	// ######################
	// Navigation (End)
	// ######################

	return (
		<PageWrapper>
			{getPollingPlaceSummaryCardForHeading(pollingPlace)}

			{getPollingPlaceNavTabs('Form', onClickBack, onTabChange)}

			<PollingPlaceNomsEditorForm
				pollingPlace={pollingPlace}
				onDoneCreatingOrEditing={onDoneCreatingOrEditing}
				isSaving={isAddingOrEditingPollingPlaceNomsLoading}
				onDelete={onDelete}
				isDeleting={isDeletingPollingPlaceNomsLoading}
				allowPasteOnTextFields={false}
			/>

			{isAddingOrEditingPollingPlaceNomsErrored === true && (
				<Alert severity="error">
					<AlertTitle>Sorry, we&lsquo;ve hit a snag</AlertTitle>
					Something went awry when we tried to submit your polling place noms changes.
				</Alert>
			)}

			{isDeletingPollingPlaceNomsErrored === true && (
				<Alert severity="error">
					<AlertTitle>Sorry, we&lsquo;ve hit a snag</AlertTitle>
					Something went awry when we tried to delete these polling place noms.
				</Alert>
			)}
		</PageWrapper>
	);
}

export default EntrypointLayer1;
