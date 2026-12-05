"""Shared role boundary for private practice-range answer-key data."""

from __future__ import annotations

from enum import Enum


class EvidenceRole(str, Enum):
    AGENT = "agent"
    GRADER = "grader"
    TRAINER = "trainer"


def require_private_role(role: EvidenceRole) -> None:
    if not isinstance(role, EvidenceRole):
        raise TypeError("role must be an EvidenceRole")
    if role not in {EvidenceRole.GRADER, EvidenceRole.TRAINER}:
        raise PermissionError("the playing agent cannot access practice answer-key evidence")
