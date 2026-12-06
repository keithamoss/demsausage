import PublicIcon from '@mui/icons-material/Public';
import { Alert, Button } from '@mui/material';
import { Link as RouterLink, useParams } from 'react-router-dom';
import { getURLParams } from '../../app/routing/navigationHelpers/navigationHelpers';
import { StyledInteractableBoxFullHeight } from '../../app/ui/styledInteractableBoxFullHeight';

/**
 * The page for old `/:election_name/stalls/:stall_id/` links from past emails.
 *
 * Round 154: the static site can't look a booth up from a stall id, so every id gets the same
 * message and a link to the election's map. A22 changes the emails to link to booths instead.
 */
function StallPermalinkEntrypoint() {
	const { urlElectionName } = getURLParams(useParams());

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
				// Re-encoded, so a name like `/attacker.example` (from `%2F`) can't make a `//host/` off-site link.
				to={`/${encodeURIComponent(urlElectionName ?? '')}/`}
			>
				Go to the map
			</Button>
		</StyledInteractableBoxFullHeight>
	);
}

export default StallPermalinkEntrypoint;
