import json

from django.db import transaction
from django.http import HttpResponseNotFound
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rq.job import Job

from demsausage.app.exceptions import BadRequest
from demsausage.app.models import Elections
from demsausage.app.sausage.loader import RollbackPollingPlaces
from demsausage.app.sausage.polling_places import data_quality
from demsausage.app.sausage.publishing import queue_election_publish
from demsausage.app.sausage.sausagelytics import get_sausagelytics
from demsausage.app.serializers import (
    ElectionsCreationSerializer,
    ElectionsSerializer,
    ElectionsStatsSerializer,
)
from demsausage.rq.jobs_loader import task_refresh_polling_place_data
from demsausage.rq.rq_utils import get_redis_connection


class ElectionsViewSet(viewsets.ModelViewSet):
    """
    API endpoint that allows elections to be viewed and edited.
    """

    queryset = Elections.objects.order_by("-election_day")
    serializer_class = ElectionsStatsSerializer
    permission_classes = (IsAuthenticated,)

    def get_serializer_class(self):
        if self.action == "create":
            return ElectionsCreationSerializer
        return super(ElectionsViewSet, self).get_serializer_class()

    @action(
        detail=True,
        methods=["post"],
        permission_classes=(IsAuthenticated,),
        serializer_class=ElectionsSerializer,
    )
    @transaction.atomic
    def set_primary(self, request, pk=None, format=None):
        self.get_queryset().filter(is_primary=True).update(is_primary=False)

        serializer = ElectionsSerializer(
            self.get_object(), data={"is_primary": True}, partial=True
        )
        if serializer.is_valid() is True:
            serializer.save()
            return Response({})
        else:
            raise BadRequest(serializer.errors)

    @action(detail=True, methods=["post"], permission_classes=(IsAuthenticated,))
    def republish(self, request, pk=None, format=None):
        """Queue a publish of the election, for admin's Republish button (A14)."""
        queue_election_publish(self.get_object().id)
        return Response({})

    @action(
        detail=True,
        methods=["put"],
        permission_classes=(IsAuthenticated,),
        parser_classes=(MultiPartParser,),
    )
    def polling_places(self, request, pk=None, format=None):
        election = self.get_object()
        dry_run = True if str(request.data.get("dry_run", 0)) == "1" else False
        config = request.data.get("config", None)
        try:
            if config is not None and len(config) > 0:
                config = json.loads(config)
        except ValueError as e:
            raise BadRequest("Could not parse config: {}".format(e))

        job = task_refresh_polling_place_data.delay(
            election_id=election.id,
            file=request.data["file"],
            dry_run=dry_run,
            config=config,
            user_email=request.user.email,
        )
        return Response({"job_id": job.id if job is not None else None})

    @action(detail=True, methods=["get"], permission_classes=(IsAuthenticated,))
    def polling_place_loader_job(self, request, pk=None, format=None):
        job_id = request.query_params.get("job_id", None)

        if job_id is not None:
            job = Job.fetch(job_id, connection=get_redis_connection())
            jobStatus = job.get_status()

            response = None
            if jobStatus == "finished":
                results = job.meta.get("_polling_place_loading_results", None) or {}
                response = {
                    "message": "Done",
                    "payload": results.get("payload", None),
                }

            return Response(
                {
                    "status": jobStatus,
                    "stages_log": job.meta.get(
                        "_polling_place_loading_stages_log", None
                    ),
                    "response": response,
                }
            )
        raise BadRequest("No job_id provided")

    @action(detail=True, methods=["post"], permission_classes=(IsAuthenticated,))
    @transaction.atomic
    def polling_places_rollback(self, request, pk=None, format=None):
        election = self.get_object()
        dry_run = True if request.data.get("dry_run", None) == "1" else False

        rollback = RollbackPollingPlaces(election, dry_run)
        rollback.run()

        if rollback.is_dry_run() is True:
            raise BadRequest({"message": "Rollback", "logs": rollback.collects_logs()})
        rollback.collects_logs()
        return Response({})

    @action(detail=True, methods=["get"], permission_classes=(IsAuthenticated,))
    def stats(self, request, pk=None, format=None):
        stats = get_sausagelytics(self.get_object())
        if stats is None:
            return HttpResponseNotFound()
        return Response(stats.get_stats())

    @action(detail=True, methods=["get"], permission_classes=(IsAuthenticated,))
    def data_quality(self, request, pk=None, format=None):
        election = self.get_object()

        if election.id != 27:
            return HttpResponseNotFound()

        report = data_quality(election)
        return Response({"report": report})
