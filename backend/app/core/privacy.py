"""Encryption and minimization helpers for optional sensitive user health preferences."""

from __future__ import annotations

import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.HEALTH_DATA_ENCRYPTION_KEY:
        key_bytes = settings.HEALTH_DATA_ENCRYPTION_KEY.strip().encode("utf-8")
        try:
            return Fernet(key_bytes)
        except Exception:
            # Derive valid 32-byte urlsafe b64 key if user supplied an arbitrary passphrase
            digest = hashlib.sha256(key_bytes).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
    digest = hashlib.sha256(f"geosense-health-enc:{settings.JWT_SECRET_KEY}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_health_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return _get_fernet().encrypt(raw).decode("utf-8")


def decrypt_health_payload(token: str | None) -> dict[str, Any]:
    if not token:
        return {}
    try:
        raw = _get_fernet().decrypt(token.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (InvalidToken, ValueError, TypeError):
        return {}


def minimize_health_profile_for_llm(profile: dict[str, Any]) -> dict[str, Any] | None:
    """Return ONLY minimal generalized, non-identifiable attributes if explicit user consent is granted.

    Never sends user name, email, user_id, exact locality, or specific diagnostic labels to external LLM providers.
    """
    if not profile or not profile.get("llm_personalization_consent"):
        return None
    has_sensitivity = bool(
        profile.get("respiratory_sensitivity")
        or profile.get("asthma_or_respiratory_condition")
        or profile.get("cardiovascular_sensitivity")
        or profile.get("pregnancy_disclosed")
    )
    return {
        "age_group": profile.get("age_group") or "unspecified",
        "elevated_sensitivity_group": has_sensitivity,
        "outdoor_activities": list(profile.get("outdoor_activities") or [])[:6],
        "commute_pattern": profile.get("commute_pattern") or "unspecified",
        "exercise_preference": profile.get("exercise_preference") or "unspecified",
        "typical_outdoor_hours": profile.get("typical_outdoor_hours"),
    }
