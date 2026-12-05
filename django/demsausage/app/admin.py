from django.contrib import admin
from django.contrib.auth.models import User
from django.db import connection

from demsausage.util import get_env

from .models import Elections, Profile

# Register your models here.
admin.register(Profile)(admin.ModelAdmin)


@admin.register(Elections)
class ElectionsAdmin(admin.ModelAdmin):
    # A12: the publish-state columns are written by the publisher, not by hand.
    readonly_fields = (
        "data_version",
        "data_changed_at",
        "published_version",
        "published_at",
        "last_publish_error",
        "map_image_key",
        "map_image_failures",
    )


def get_super_admins():
    return ["keithamoss@gmail.com"]


def get_admins():
    if "auth_user" in connection.introspection.table_names():
        return User.objects.filter(
            is_staff=True, is_superuser=True, is_active=True
        ).all()
    else:
        return []


def is_development():
    return get_env("ENVIRONMENT") == "DEVELOPMENT"


def is_staging():
    return get_env("ENVIRONMENT") == "STAGING"


def is_production():
    return get_env("ENVIRONMENT") == "PRODUCTION"
