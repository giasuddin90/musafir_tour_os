"""Musafir Travel OS project package; exposes the Celery app for workers."""

from core.celery import app as celery_app

__all__ = ["celery_app"]
