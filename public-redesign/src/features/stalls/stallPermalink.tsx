import PublicIcon from '@mui/icons-material/Public';
import { Alert, Button, LinearProgress } from '@mui/material';
import { skipToken } from '@reduxjs/toolkit/query';
import { Navigate, Link as RouterLink, useLocation, useParams } from 'react-router-dom';
import { getURLParams } from '../../app/routing/navigationHelpers/navigationHelpers';
import { getStringParamOrUndefined } from '../../app/routing/routingHelpers';
import { useGetElectionsQuery } from '../../app/services/elections';
import { useGetPollingPlaceByStallIdLookupQuery } from '../../app/services/pollingPlaces';
import { StyledInteractableBoxFullHeight } from '../../app/ui/styledInteractableBoxFullHeight';
import { getPollingPlacePermalinkFromProps } from '../pollingPlaces/pollingPlaceHelpers';
import PollingPlaceLoadError from '../pollingPlaces/pollingPlaceLoadError';

/**
 * The page for `/:election_name/stalls/:stall_id/`, the stall links in emails: goes to the stall's booth.
 *
 * Emails link to the stall because its id never changes, while a booth can get a new id and name each time
 * the election's booths are loaded.
 */
function StallPermalinkEntrypoint() {
	const params = useParams();
	const { search } = useLocation();
	const { urlElectionName } = getURLParams(params);
	const stallId = getStringParamOrUndefined(params, 'stall_id');

	const elections = useGetElectionsQuery();
	const election = Object.values(elections.data?.entities ?? {}).find((e) => e.name_url_safe === urlElectionName);
	const stallLookup = useGetPollingPlaceByStallIdLookupQuery(
		election !== undefined && stallId !== undefined ? { electionId: election.id, stallId } : skipToken,
	);

	const pollingPlace = stallLookup.data;
	// The elections list has to load first, so its errors show here too.
	const { error, refetch } = elections.error !== undefined ? elections : stallLookup;
	const isFetching = elections.isFetching || stallLookup.isFetching;

	if (election !== undefined && pollingPlace !== undefined) {
		const { name, premises, state } = pollingPlace;
		// Replaces this page in the history, so Back doesn't come here and get sent on again.
		return (
			<Navigate
				to={getPollingPlacePermalinkFromProps(election.name_url_safe, name, premises, state) + search}
				replace={true}
			/>
		);
	}

	if (isFetching === true && error === undefined) {
		return <LinearProgress color="secondary" />;
	}

	if (error !== undefined && !('status' in error && error.status === 404)) {
		return (
			<StyledInteractableBoxFullHeight>
				<PollingPlaceLoadError
					error={error}
					isFetching={isFetching}
					onTryAgain={refetch}
					prunedTitle="There’s newer information about this stall."
				>
					Something went awry when we tried to load this stall.
				</PollingPlaceLoadError>
			</StyledInteractableBoxFullHeight>
		);
	}

	return (
		<StyledInteractableBoxFullHeight>
			<Alert severity="info" sx={{ mb: 2 }}>
				This link no longer works. Find the booth on the map.
			</Alert>

			<Button
				size="small"
				variant="outlined"
				startIcon={<PublicIcon />}
				component={RouterLink}
				// Encode the name so the map link always stays on this site.
				to={`/${encodeURIComponent(urlElectionName ?? '')}/`}
			>
				Go to the map
			</Button>
		</StyledInteractableBoxFullHeight>
	);
}

export default StallPermalinkEntrypoint;
