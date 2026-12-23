"""HAMIOS — de naam van een regio in de taal van het scherm (propagatie-advies)."""

from __future__ import annotations

from .i18n import tr


def _region(code: str) -> str:
    return tr(f"region.{code}")
