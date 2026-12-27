"""Demande des permissions Android nécessaires (sans contournement)."""

from __future__ import annotations

from typing import Callable, Optional

from . import android_utils


def required_permissions_for_sdk(sdk: int) -> list[str]:
    """Noms logiques des permissions utiles selon la version d'Android."""
    permissions = ["INTERNET"]
    if sdk and sdk <= 28:
        permissions += ["READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE"]
    elif sdk and sdk <= 32:
        permissions += ["READ_EXTERNAL_STORAGE"]
    # API 33+ : le stockage propre à l'application et MediaStore ne
    # nécessitent aucune permission de stockage dangereuse.
    return permissions


def request_runtime_permissions(
    callback: Optional[Callable[[bool, str], None]] = None,
) -> None:
    """Demande les permissions au démarrage sur Android (no-op ailleurs)."""
    if not android_utils.is_android():
        if callback:
            callback(True, "Aucune permission requise sur cet appareil.")
        return
    try:
        from android.permissions import Permission, request_permissions

        sdk = android_utils.sdk_int()
        names = required_permissions_for_sdk(sdk)
        permission_values = []
        for name in names:
            value = getattr(Permission, name, None)
            if value is not None:
                permission_values.append(value)
        if not permission_values:
            if callback:
                callback(True, "")
            return

        def _on_result(permissions, grants):
            if callback:
                granted = bool(grants) and any(bool(g) for g in grants)
                callback(
                    granted,
                    "" if granted else "Certaines permissions ont été refusées.",
                )

        request_permissions(permission_values, _on_result)
    except Exception as exc:
        if callback:
            callback(False, f"Permissions indisponibles : {exc}")
