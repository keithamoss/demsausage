import hashlib
import hmac
import time
from random import getrandbits

import requests
from django.forms.models import model_to_dict
from rest_framework.exceptions import APIException

from demsausage.app.admin import (
    get_admins,
    get_super_admins,
    is_development,
    is_production,
)
from demsausage.app.enums import (
    PollingPlaceStatus,
    StallSubmitterType,
    StallTipOffSource,
)
from demsausage.app.sausage.polling_places import getFoodDescription
from demsausage.util import get_env, get_url_safe_election_name


class MailgunException(APIException):
    pass


def create_stall_edit_url(
    site_url, election_name_url_safe, stall_ulid, token, signature
):
    """Return the public site link a submitter uses to edit their stall.

    The link carries the stall's ULID, not its internal id (A8). It still goes in
    the `stall_id` parameter, which the edit page and API accept either way, so
    links sent before A8 keep working.

    Example: "https://democracysausage.org/edit-stall/nsw_2027/?stall_id=01J...&token=...&signature=..."
    """
    return f"{site_url}/edit-stall/{election_name_url_safe}/?stall_id={stall_ulid}&token={token}&signature={signature}"


def send(body):
    if is_development() is True:
        print(
            f"Mailgun Dev Wrapper: Subject = {body['subject']}, To = {body['to']}, HTML = {body['html']}"
        )
        return True

    else:
        r = requests.post(
            get_env("MAILGUN_API_BASE_URL") + "/messages",
            auth=("api", get_env("MAILGUN_API_KEY")),
            data={
                **{
                    "from": get_env("MAILGUN_FROM_ADDRESS"),
                    "h:Reply-To": get_env("MAILGUN_REPLY_TO_ADDRESS"),
                },
                **body,
            },
        )

        if r.status_code != 200:
            raise MailgunException(
                "Mailgun Error ({}): {}".format(r.status_code, r.text)
            )
        return True


def get_mail_template(template_name, params=None):
    with open(
        "/app/demsausage/app/sausage/mail_templates/{}.html".format(template_name)
    ) as f:
        return f.read().format_map(params)


def send_stall_submitted_email(stall):
    # Unofficial stalls declined before official polling places loaded still have no polling place
    if stall.election.polling_places_loaded is False or stall.polling_place is None:
        location_info = stall.location_info
        stall_name = location_info["name"]
    else:
        location_info = model_to_dict(stall.polling_place)
        stall_name = location_info["premises"]

    token = str(getrandbits(128))
    signature = make_confirmation_hash(stall.id, token)

    if stall.submitter_type == StallSubmitterType.OWNER:
        subject = f"Your Democracy Sausage stall for {stall_name} has been received!"
        html = get_mail_template(
            "stall_submitted_owner",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "STALL_NAME": stall.name,
                "STALL_DESCRIPTION": stall.description,
                "STALL_OPENING_HOURS": stall.opening_hours,
                "STALL_WEBSITE": stall.website,
                "DELICIOUSNESS": getFoodDescription(stall),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
            },
        )
    elif stall.submitter_type == StallSubmitterType.TIPOFF:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been received!"
        )
        html = get_mail_template(
            "stall_submitted_tipoff",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "DELICIOUSNESS": getFoodDescription(stall),
                "TIPOFF_SOURCE": (
                    stall.tipoff_source.title()
                    if stall.tipoff_source != StallTipOffSource.Other
                    else f"{stall.tipoff_source.title()} ({stall.tipoff_source_other})"
                ),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
            },
        )
    elif stall.submitter_type == StallSubmitterType.TIPOFF_RUN_OUT:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been received!"
        )
        html = get_mail_template(
            "stall_submitted_tipoff_run_out",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "TIPOFF_SOURCE": stall.tipoff_source_other,
            },
        )

    elif stall.submitter_type == StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been received!"
        )
        html = get_mail_template(
            "stall_submitted_tipoff_red_cross_of_shame",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "TIPOFF_SOURCE": stall.tipoff_source_other,
            },
        )
    else:
        subject = "Democracy Sausage error! No one should ever see this messsage!"
        html = "Could not locate a valid email template for! No one should ever see this message!"

    return send(
        {
            "to": stall.email,
            "subject": subject,
            "html": html,
        }
    )


def send_stall_approved_email(stall):
    if stall.election.polling_places_loaded is False or stall.polling_place is None:
        location_info = stall.location_info
        stall_name = location_info["name"]
    else:
        location_info = model_to_dict(stall.polling_place)
        stall_name = location_info["premises"]

    token = str(getrandbits(128))
    signature = make_confirmation_hash(stall.id, token)

    if stall.submitter_type == StallSubmitterType.OWNER:
        subject = f"Your Democracy Sausage stall for {stall_name} has been approved!"
        html = get_mail_template(
            "stall_approved_with_mail_optout_owner",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "STALL_NAME": stall.name,
                "STALL_DESCRIPTION": stall.description,
                "STALL_OPENING_HOURS": stall.opening_hours,
                "STALL_WEBSITE": stall.website,
                "DELICIOUSNESS": getFoodDescription(stall),
                "STALL_PERMALINK": "{site_url}/{election_name}/stalls/{stall_id}".format(
                    site_url=get_env("PUBLIC_SITE_URL"),
                    stall_id=stall.id,
                    election_name=get_url_safe_election_name(stall.election.name),
                ),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
                "CONFIRM_OPTOUT_URL": "{api_url}/0.1/mail/opt_out/?format=json&stall_id={stall_id}&token={token}&signature={signature}".format(
                    api_url=get_env("PUBLIC_API_BASE_URL"),
                    stall_id=stall.ulid,
                    token=token,
                    signature=signature,
                ),
            },
        )
    elif stall.submitter_type == StallSubmitterType.TIPOFF:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been approved!"
        )
        html = get_mail_template(
            "stall_approved_with_mail_optout_tipoff",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "DELICIOUSNESS": getFoodDescription(stall),
                "TIPOFF_SOURCE": (
                    stall.tipoff_source.title()
                    if stall.tipoff_source != StallTipOffSource.Other
                    else f"{stall.tipoff_source.title()} ({stall.tipoff_source_other})"
                ),
                "STALL_PERMALINK": "{site_url}/{election_name}/stalls/{stall_id}".format(
                    site_url=get_env("PUBLIC_SITE_URL"),
                    stall_id=stall.id,
                    election_name=get_url_safe_election_name(stall.election.name),
                ),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
                "CONFIRM_OPTOUT_URL": "{api_url}/0.1/mail/opt_out/?format=json&stall_id={stall_id}&token={token}&signature={signature}".format(
                    api_url=get_env("PUBLIC_API_BASE_URL"),
                    stall_id=stall.ulid,
                    token=token,
                    signature=signature,
                ),
            },
        )
    elif stall.submitter_type == StallSubmitterType.TIPOFF_RUN_OUT:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been approved!"
        )
        html = get_mail_template(
            "stall_approved_with_mail_optout_tipoff_run_out",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "TIPOFF_SOURCE": stall.tipoff_source_other,
                "STALL_PERMALINK": "{site_url}/{election_name}/stalls/{stall_id}".format(
                    site_url=get_env("PUBLIC_SITE_URL"),
                    stall_id=stall.id,
                    election_name=get_url_safe_election_name(stall.election.name),
                ),
                "CONFIRM_OPTOUT_URL": "{api_url}/0.1/mail/opt_out/?format=json&stall_id={stall_id}&token={token}&signature={signature}".format(
                    api_url=get_env("PUBLIC_API_BASE_URL"),
                    stall_id=stall.ulid,
                    token=token,
                    signature=signature,
                ),
            },
        )

    elif stall.submitter_type == StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME:
        subject = (
            f"Your Democracy Sausage stall tip off for {stall_name} has been approved!"
        )
        html = get_mail_template(
            "stall_approved_with_mail_optout_tipoff_red_cross_of_shame",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "TIPOFF_SOURCE": stall.tipoff_source_other,
                "STALL_PERMALINK": "{site_url}/{election_name}/stalls/{stall_id}".format(
                    site_url=get_env("PUBLIC_SITE_URL"),
                    stall_id=stall.id,
                    election_name=get_url_safe_election_name(stall.election.name),
                ),
                "CONFIRM_OPTOUT_URL": "{api_url}/0.1/mail/opt_out/?format=json&stall_id={stall_id}&token={token}&signature={signature}".format(
                    api_url=get_env("PUBLIC_API_BASE_URL"),
                    stall_id=stall.ulid,
                    token=token,
                    signature=signature,
                ),
            },
        )
    else:
        subject = "Democracy Sausage error! No one should ever see this messsage!"
        html = "Could not locate a valid email template for the approval email! No one should ever see this message!"

    return send(
        {
            "to": stall.email,
            "subject": subject,
            "html": html,
        }
    )


def get_stall_permalink(stall):
    return "{site_url}/{election_name}/stalls/{stall_id}".format(
        site_url=get_env("PUBLIC_SITE_URL"),
        stall_id=stall.id,
        election_name=get_url_safe_election_name(stall.election.name),
    )


# Edited stalls may never have been approved (e.g. unofficial submissions with no polling place yet), so the permalink would lead nowhere
def get_edited_stall_promotion_html(stall, promote_text):
    polling_place = stall.polling_place
    if (
        polling_place is None
        or polling_place.status != PollingPlaceStatus.ACTIVE
        or polling_place.noms is None
        or polling_place.noms.deleted is True
    ):
        return ""

    permalink = get_stall_permalink(stall)
    return f'<strong>Promoting your stall</strong>\n<br />\n{promote_text} <a href="{permalink}">{permalink}</a>\n<br />\n<br />\n'


def send_stall_edited_email(stall):
    if stall.election.polling_places_loaded is False or stall.polling_place is None:
        location_info = stall.location_info
        stall_name = location_info["name"]
    else:
        location_info = model_to_dict(stall.polling_place)
        stall_name = location_info["premises"]

    token = str(getrandbits(128))
    signature = make_confirmation_hash(stall.id, token)

    if stall.submitter_type == StallSubmitterType.OWNER:
        html = get_mail_template(
            "stall_edited_owner",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "STALL_NAME": stall.name,
                "STALL_DESCRIPTION": stall.description,
                "STALL_OPENING_HOURS": stall.opening_hours,
                "STALL_WEBSITE": stall.website,
                "DELICIOUSNESS": getFoodDescription(stall),
                "STALL_PROMOTION": get_edited_stall_promotion_html(
                    stall,
                    "If you'd like to promote your stall by linking back to Democracy Sausage you can use this link:",
                ),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
            },
        )
    elif stall.submitter_type == StallSubmitterType.TIPOFF:
        html = get_mail_template(
            "stall_edited_tipoff",
            {
                "POLLING_PLACE_NAME": location_info["name"],
                "POLLING_PLACE_ADDRESS": location_info["address"],
                "DELICIOUSNESS": getFoodDescription(stall),
                "TIPOFF_SOURCE": (
                    stall.tipoff_source.title()
                    if stall.tipoff_source != StallTipOffSource.Other
                    else f"{stall.tipoff_source.title()} ({stall.tipoff_source_other})"
                ),
                "STALL_PROMOTION": get_edited_stall_promotion_html(
                    stall,
                    "If you'd like to promote the stall by linking back to Democracy Sausage you can use this link:",
                ),
                "STALL_EDIT_URL": create_stall_edit_url(
                    get_env("PUBLIC_SITE_URL"),
                    get_url_safe_election_name(stall.election.name),
                    stall.ulid,
                    token,
                    signature,
                ),
            },
        )
    elif (
        stall.submitter_type == StallSubmitterType.TIPOFF_RUN_OUT
        or stall.submitter_type == StallSubmitterType.TIPOFF_RED_CROSS_OF_SHAME
    ):
        # Note: We don't allow stall editing for stalls that were Run Out or Red Cross of Shame Tip Offs.
        return
    else:
        html = "Could not locate a valid email template! No one should ever see this message!"

    return send(
        {
            "to": stall.email,
            "subject": "Your changes to your Democracy Sausage stall for {} have been received!".format(
                stall_name
            ),
            "html": html,
        }
    )


def send_pending_stall_reminder_email(pending_stall_count):
    if is_production() is True:
        admin_emails = [u.email for u in get_admins()]
    else:
        admin_emails = get_super_admins()

    if len(admin_emails) > 0:
        return send(
            {
                "to": ", ".join(admin_emails),
                "subject": f"Reminder: There are {pending_stall_count} Democracy Sausage stalls waiting to be reviewed ({get_env('ENVIRONMENT')})",
                "html": get_mail_template("pending_stall_reminder"),
            }
        )


def send_monthly_reminder_heartbeat_email():
    import datetime

    if datetime.datetime.today().day == 1:
        return send(
            {
                "to": ", ".join(get_super_admins()),
                "subject": f"This is your monthly hearbeat email for the Democracy Sausage ({get_env('ENVIRONMENT')}) pending stalls reminder email",
                "html": "Nothing to see here.",
            }
        )


def generate_signature(key, msg):
    return hmac.new(
        bytes(key, "latin-1"), bytes(msg, "latin-1"), hashlib.sha256
    ).hexdigest()


# https://documentation.mailgun.com/en/latest/user_manual.html#webhooks
def verify_webhook(token, timestamp, signature):
    # Check if the timestamp is fresh
    if abs(time.time() - timestamp) > 30:  # seconds
        return False

    return (
        generate_signature(get_env("MAILGUN_API_KEY"), "{}{}".format(timestamp, token))
        == signature
    )


def make_confirmation_hash(stall_id, token):
    return generate_signature(get_env("SECRET_KEY"), "{}{}".format(stall_id, token))
