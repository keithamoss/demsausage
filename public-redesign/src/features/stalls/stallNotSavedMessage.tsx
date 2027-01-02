import { Alert, AlertTitle, Button, Snackbar, Stack } from '@mui/material';
import { mobileStepperMinHeight, stallFormId } from './stallFormHelpers';

interface Props {
	title: string;
	message: string;
	emailButtonLabel: string;
	emailLink: string;
	onClose: () => void;
}

/** Shown just above a stall form's Submit button when Django couldn't save the stall. */
export default function StallNotSavedMessage({ title, message, emailButtonLabel, emailLink, onClose }: Props) {
	return (
		<Snackbar
			open={true}
			anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
			sx={{ bottom: { xs: mobileStepperMinHeight + 8, sm: mobileStepperMinHeight + 8 } }}
		>
			<Alert severity="error" elevation={6} onClose={onClose} sx={{ width: '100%' }}>
				<AlertTitle>{title}</AlertTitle>
				{message}

				<Stack direction="row" spacing={1} useFlexGap sx={{ mt: 2, flexWrap: 'wrap' }}>
					{/* Submits the form again as it is now, so it picks up anything changed since. */}
					<Button type="submit" form={stallFormId} size="small" variant="contained" color="error">
						Try again
					</Button>

					<Button href={emailLink} size="small" variant="outlined" color="error">
						{emailButtonLabel}
					</Button>
				</Stack>
			</Alert>
		</Snackbar>
	);
}
