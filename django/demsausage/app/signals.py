from django.contrib.auth.models import User
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from simple_history.models import HistoricalRecords
from simple_history.signals import pre_create_historical_record

from demsausage.app.enums import PollingPlaceStatus, StallStatus
from demsausage.app.models import (
    PUBLISHED_BOOTH_FIELDS,
    PUBLISHED_NOMS_FIELDS,
    Elections,
    PollingPlaceNoms,
    PollingPlaces,
    Profile,
    Stalls,
)
from demsausage.app.sausage.discord import send_discord_webhook_message
from demsausage.app.sausage.elections import clear_elections_cache
from demsausage.app.sausage.publishing import queue_election_publish


@receiver(post_save, sender=PollingPlaceNoms)
def regenerate_geojson_for_noms_change(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    # We only need to update when the "noms" field of an existing noms record changes
    # The other post_save() and post_delete() signals below takes care of regenerating GeoJSON for
    # newly created or deleted noms records. We handle it this way because this post_save() triggers before the post_save() that actually links the polling_place and noms records.
    # Any field the points or card files publish (A15), not just noms: an
    # approval can change only the opening hours or description.
    if created is False and any(
        instance.tracker.has_changed(field) for field in PUBLISHED_NOMS_FIELDS
    ):
        queue_election_publish(instance.polling_place.election_id)


@receiver(post_save, sender=PollingPlaceNoms)
def regenerate_geojson_for_noms_soft_delete(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    # Regenerate GeoJSON when a noms gets soft deleted by an admin
    if created is False and instance.tracker.has_changed("deleted") is True:
        queue_election_publish(instance.polling_place.election_id)


# I'm not actually sure if this ever runs into the if branch - since a delete noms would never know it's election_id
# @TODO The better approach in future might be to change this from a OneToOneField to something else that doesn't mean .delete() cascades to delete either the PollingPlace or the Noms when the other is deleted - since that's not really our intent.
# i.e. We want to delete Noms without deleting a PollingPlace and we never delete PollingPlaces.
# We worked around this in the redesign by adding delete_polling_place_noms() in views.py, but it's not ideal and ripe for reconsideration when we get around to a rewrite of the spaghetti mess of the backend.
@receiver(post_delete, sender=PollingPlaceNoms)
def regenerate_geojson_for_noms_deletion(sender, instance, **kwargs):
    if hasattr(instance, "polling_place") and instance.polling_place is not None:
        queue_election_publish(instance.polling_place.election_id)


# I think this is only for when we have unofficial polling places?
# The usual polling place loading process triggers the function, but
# the logic prevents it getting to cache regeneration.
@receiver(post_save, sender=PollingPlaces)
def regenerate_geojson_for_new_polling_place_or_noms_link(
    sender, instance, created, **kwargs
):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    # A15: also when a field the points or card files publish changes, or the
    # booth stops (or starts) being active, so its card isn't left stale.
    if created is True:
        if instance.status == PollingPlaceStatus.ACTIVE:
            queue_election_publish(instance.election_id)
    elif any(instance.tracker.has_changed(field) for field in PUBLISHED_BOOTH_FIELDS):
        queue_election_publish(instance.election_id)


@receiver(post_save, sender=Elections)
@receiver(post_delete, sender=Elections)
def clear_elections_json(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    clear_elections_cache()


@receiver(post_save, sender=Elections)
def publish_election_on_save(sender, instance, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    # A14: only the publish worker writes elections.json, so a save queues a
    # publish rather than building the file here. The worker writes the
    # publish columns with .update(), which doesn't fire this signal.
    queue_election_publish(instance.id)


@receiver(post_save, sender=User)
def create_user(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    if created:
        is_approved = True
        Profile.objects.create(user=instance, is_approved=is_approved)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    instance.profile.save()


@receiver(pre_create_historical_record)
def pre_create_historical_record_callback(sender, **kwargs):
    history_instance = kwargs["history_instance"]

    # When running in an RQ task there's no request object
    if hasattr(HistoricalRecords.thread, "request"):
        forwarded_for = HistoricalRecords.thread.request.META["HTTP_X_FORWARDED_FOR"]
        if ", " in forwarded_for:
            # 123.4.5.6, 172.68.2.109
            # Remote IP, Docker NGinx Container IP
            remote_addr, rest = forwarded_for.split(", ")
            history_instance.ip_address = remote_addr
        else:
            history_instance.ip_address = forwarded_for
    else:
        history_instance.ip_address = None


@receiver(pre_save, sender=Stalls)
def pre_save_stall_track_previous_status(sender, instance, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    if instance.tracker.has_changed("status") is True:
        try:
            old_instance = Stalls.objects.get(id=instance.id)
            instance.previous_status = old_instance.status
        except Stalls.DoesNotExist:  # Handle initial object creation
            return None


@receiver(post_save, sender=Stalls)
def post_save_stall_status_changed_to_pending(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    if (
        instance.tracker.has_changed("status") is True
        and instance.status == StallStatus.PENDING
    ):
        messageSubmissionType = (
            "We've just received a new submission."
            if created is True
            else "We've just received edits to a submission."
        )

        pendingStallsCount = Stalls.objects.filter(status=StallStatus.PENDING).count()
        messagePendingStallsStatus = f"There {'are' if pendingStallsCount > 1 else 'is'} {pendingStallsCount} waiting in the queue now!"

        send_discord_webhook_message(
            f"{messageSubmissionType} {messagePendingStallsStatus}"
        )


@receiver(post_save, sender=Stalls)
def post_save_stall_status_changed_to_not_pending(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    if (
        instance.tracker.has_changed("status") is True
        and instance.status != StallStatus.PENDING
    ):
        triagerName = (
            instance.triaged_by.first_name.split(" ")[0]
            if instance.triaged_by is not None
            else "Unknown"
        )

        if Stalls.objects.filter(status=StallStatus.PENDING).count() == 0:
            send_discord_webhook_message(
                f"{triagerName} just cleared out the queue, we're all good now 🙂"
            )


@receiver(post_save, sender=Stalls)
def publish_election_on_stall_status_change(sender, instance, created, **kwargs):
    # A21: loaddata saves fixture rows "raw"; don't queue, cache or notify.
    if kwargs.get("raw"):
        return

    # A15: an approval sets the booth's has_approved_subs, which its card
    # publishes, even when the approved stall changed nothing else. It's the
    # booth's election that's published: admins can link a stall to a booth in
    # another election.
    if created is False and (
        instance.polling_place_id is not None and instance.tracker.has_changed("status")
    ):
        queue_election_publish(instance.polling_place.election_id)

    # Moving or unlinking the stall changes both booths' cards, and the old
    # booth can be in another election (admins can change both fields).
    if created is False and instance.tracker.has_changed("polling_place_id"):
        if instance.polling_place_id is not None:
            queue_election_publish(instance.polling_place.election_id)
        previous_id = instance.tracker.previous("polling_place_id")
        previous = PollingPlaces.objects.filter(id=previous_id).first()
        if previous is not None:
            queue_election_publish(previous.election_id)


@receiver(post_delete, sender=Stalls)
def publish_election_on_stall_delete(sender, instance, **kwargs):
    # A15: a deleted stall no longer counts towards its booth's has_approved_subs.
    if instance.polling_place_id is not None:
        queue_election_publish(instance.polling_place.election_id)
