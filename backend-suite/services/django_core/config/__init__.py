from __future__ import annotations  # WHY: Keep type annotations lazy cleanly at package import time. | DOES: Enables PEP 563 annotations. | HOW: Compiler directive. | NEXT: Import Celery app so Django loads `@shared_task` reliably.

from .celery import app as celery_app  # WHY: Django's official Celery pattern ensures the Celery app boots whenever Django starts. | DOES: Imports `celery_app` from sibling `celery.py`. | HOW: Package relative import. | NEXT: Expose `celery_app` in `__all__`.

__all__ = ("celery_app",)  # WHY: Restricts wildcard exports cleanly to the Celery app singleton. | DOES: Declares public package symbol tuple. | HOW: Module-level `__all__`. | NEXT: Configure `config/settings.py` next.
