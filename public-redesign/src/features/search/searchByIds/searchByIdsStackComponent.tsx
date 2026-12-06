import { Box, LinearProgress, styled } from '@mui/material';
import { skipToken } from '@reduxjs/toolkit/query';
import React, { useCallback } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useAppSelector } from '../../../app/hooks/store';
import { getStringParamOrEmptyString } from '../../../app/routing/routingHelpers';
import type { Election } from '../../../app/services/elections';
import { useGetPollingPlaceByIdsLookupQuery } from '../../../app/services/pollingPlaces';
import { getCSVStringsAsFloats } from '../../../app/utils';
import { selectMapFilterSettings } from '../../app/appSlice';
import { doesPollingPlaceSatisifyFilterCriteria, hasFilterOptions } from '../../map/mapFilterHelpers';
import PollingPlaceLoadError from '../../pollingPlaces/pollingPlaceLoadError';
import type { IPollingPlace } from '../../pollingPlaces/pollingPlacesInterfaces';
import { onViewOnMap } from '../searchBarHelpers';
import SearchResultsPollingPlaceCard from '../shared/searchResultsPollingPlaceCard';
import SearchByIdsResultsContainer from './searchResultsContainer/searchByIdsResultsContainer';

const StyledBox = styled(Box)(({ theme }) => ({
	padding: theme.spacing(1),
}));

interface Props {
	election: Election;
	onChoosePollingPlace: (pollingPlace: IPollingPlace) => void;
}

export default function SearchByIdsStackComponent(props: Props) {
	const { election, onChoosePollingPlace } = props;

	const params = useParams();
	const navigate = useNavigate();

	const urlPollingPlaceIds = getCSVStringsAsFloats(getStringParamOrEmptyString(params, 'polling_place_ids'));

	const mapFilterSettings = useAppSelector((state) => selectMapFilterSettings(state, election.id));

	// ######################
	// Polling Place By Ids Query
	// ######################
	const {
		data: pollingPlaceByIdsResult,
		error: errorFetchingPollingPlacesByIds,
		isFetching: isFetchingPollingPlacesByIds,
		isSuccess: isSuccessFetchingPollingPlacesByIds,
		refetch,
	} = useGetPollingPlaceByIdsLookupQuery(
		urlPollingPlaceIds.length >= 1 ? { electionId: election.id, pollingPlaceIds: urlPollingPlaceIds } : skipToken,
	);

	const pollingPlaceNearbyResultsFiltered =
		isFetchingPollingPlacesByIds === false &&
		isSuccessFetchingPollingPlacesByIds === true &&
		pollingPlaceByIdsResult !== undefined
			? pollingPlaceByIdsResult.filter(
					(pollingPlace) =>
						doesPollingPlaceSatisifyFilterCriteria(pollingPlace, mapFilterSettings, election.id) === true,
				)
			: undefined;

	const onClickViewOnMap = useCallback(
		() => onViewOnMap(params, navigate, pollingPlaceNearbyResultsFiltered),
		[params, navigate, pollingPlaceNearbyResultsFiltered],
	);
	// ######################
	// Polling Place By Ids Query (End)
	// ######################

	return (
		<React.Fragment>
			{isFetchingPollingPlacesByIds === true && <LinearProgress color="secondary" />}

			<StyledBox>
				<PollingPlaceLoadError
					error={errorFetchingPollingPlacesByIds}
					isFetching={isFetchingPollingPlacesByIds}
					onTryAgain={refetch}
					prunedTitle="There’s newer information about these polling places."
				>
					Something went awry when we tried to load your list of polling places.
				</PollingPlaceLoadError>

				{pollingPlaceNearbyResultsFiltered !== undefined && (
					<SearchByIdsResultsContainer
						election={election}
						numberOfResults={pollingPlaceNearbyResultsFiltered.length}
						isFiltered={hasFilterOptions(mapFilterSettings, election.id) === true}
						pollingPlacesLoaded={election.polling_places_loaded}
						onViewOnMap={onClickViewOnMap}
					>
						{pollingPlaceNearbyResultsFiltered.map((pollingPlace) => (
							<SearchResultsPollingPlaceCard
								key={pollingPlace.id}
								pollingPlace={pollingPlace}
								onChoosePollingPlaceLabel="Learn More"
								onChoosePollingPlace={onChoosePollingPlace}
							/>
						))}
					</SearchByIdsResultsContainer>
				)}
			</StyledBox>
		</React.Fragment>
	);
}
