from __future__ import annotations  # WHY: Keep annotations lazy across Django app config. | DOES: Defers type hint parsing. | HOW: PEP 563 directive. | NEXT: Import `AppConfig`.

from django.apps import AppConfig  # WHY: Registers `apps.telecom` cleanly with Django's app registry. | DOES: Imports `AppConfig`. | HOW: Django framework import. | NEXT: Define `TelecomConfig`.


class TelecomConfig(AppConfig):  # WHY: Configures `apps.telecom` metadata explicitly. | DOES: Binds app name `"apps.telecom"` and 64-bit auto-field default. | HOW: Subclasses `AppConfig`. | NEXT: Set `default_auto_field` and `name`.
    default_auto_field = "django.db.models.BigAutoField"  # WHY: Uses 64-bit PKs by default. | DOES: Sets `default_auto_field`. | HOW: String class path. | NEXT: Set `name = "apps.telecom"`.
    name = "apps.telecom"  # WHY: Matches `"apps.telecom"` in `settings.INSTALLED_APPS`. | DOES: Registers dotted app path. | HOW: Class attribute. | NEXT: Create `apps/telecom/serializers.py`.
