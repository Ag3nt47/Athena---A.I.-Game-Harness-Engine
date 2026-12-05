"""Strict, bounded conditional orders for the Windows reflex runtime."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping


MAX_RULES = 16
MAX_TTL_SECONDS = 6.0
ALLOWED_STATE_FIELDS = frozenset({"shield_pct", "contacts", "ammo", "distance_m", "game_state"})
ALLOWED_OPERATORS = frozenset({"lt", "lte", "eq", "gte", "gt"})
ALLOWED_ACTION_KEYS = frozenset({"stance", "priority_target", "weapon_pref"})


@dataclass(frozen=True)
class Condition:
    field: str
    operator: str
    value: float | str

    def matches(self, state: Mapping[str, Any]) -> bool:
        actual = state.get(self.field)
        if self.operator == "eq":
            return actual == self.value
        if not isinstance(actual, (int, float)) or not isinstance(self.value, (int, float)):
            return False
        return {
            "lt": actual < self.value,
            "lte": actual <= self.value,
            "gte": actual >= self.value,
            "gt": actual > self.value,
        }[self.operator]


@dataclass(frozen=True)
class Rule:
    condition: Condition
    action: Mapping[str, str | None]


@dataclass(frozen=True)
class ConditionalOrder:
    issued_at: float
    ttl_seconds: float
    default: Mapping[str, str | None]
    rules: tuple[Rule, ...]
    reason: str

    def expired(self, now: float) -> bool:
        return now > self.issued_at + self.ttl_seconds


@dataclass(frozen=True)
class Decision:
    action: Mapping[str, str | None]
    source: str
    veto: str | None = None


def validate_order(payload: Mapping[str, Any], vocabulary: Mapping[str, set[str]]) -> ConditionalOrder:
    allowed_top = {"t", "ttl_s", "default", "rules", "reason"}
    unknown = set(payload) - allowed_top
    if unknown:
        raise ValueError(f"unknown order fields: {sorted(unknown)}")
    issued_at = _finite_number(payload.get("t"), "t")
    ttl = _finite_number(payload.get("ttl_s"), "ttl_s")
    if not 0 < ttl <= MAX_TTL_SECONDS:
        raise ValueError(f"ttl_s must be greater than zero and no more than {MAX_TTL_SECONDS:g}")
    default = _validate_action(payload.get("default"), vocabulary)
    raw_rules = payload.get("rules", [])
    if not isinstance(raw_rules, list) or len(raw_rules) > MAX_RULES:
        raise ValueError(f"rules must be a list with no more than {MAX_RULES} entries")
    rules = tuple(_validate_rule(raw_rule, vocabulary) for raw_rule in raw_rules)
    reason = payload.get("reason", "")
    if not isinstance(reason, str) or len(reason) > 300:
        raise ValueError("reason must be a string no longer than 300 characters")
    return ConditionalOrder(issued_at, ttl, default, rules, reason)


def resolve(
    order: ConditionalOrder | None,
    *,
    now: float,
    state: Mapping[str, Any],
    fallback: Mapping[str, str | None],
    veto: str | None = None,
) -> Decision:
    if veto:
        return Decision(dict(fallback), "veto", veto)
    if order is None or order.expired(now):
        return Decision(dict(fallback), "fallback")
    for rule in order.rules:
        if rule.condition.matches(state):
            return Decision(dict(rule.action), "rule")
    return Decision(dict(order.default), "default")


def _validate_rule(raw: Any, vocabulary: Mapping[str, set[str]]) -> Rule:
    if not isinstance(raw, Mapping) or set(raw) != {"when", "then"}:
        raise ValueError("each rule must contain only when and then")
    when = raw["when"]
    if not isinstance(when, Mapping) or len(when) != 1:
        raise ValueError("when must contain exactly one state field")
    field, operation = next(iter(when.items()))
    if field not in ALLOWED_STATE_FIELDS or not isinstance(operation, Mapping) or len(operation) != 1:
        raise ValueError("condition uses an unsupported state field")
    operator, value = next(iter(operation.items()))
    if operator not in ALLOWED_OPERATORS or not isinstance(value, (int, float, str)):
        raise ValueError("condition uses an unsupported operator or value")
    if isinstance(value, (int, float)) and not isfinite(float(value)):
        raise ValueError("condition value must be finite")
    return Rule(Condition(field, operator, value), _validate_action(raw["then"], vocabulary))


def _validate_action(raw: Any, vocabulary: Mapping[str, set[str]]) -> dict[str, str | None]:
    if not isinstance(raw, Mapping) or not raw or set(raw) - ALLOWED_ACTION_KEYS:
        raise ValueError("action must use the bounded action vocabulary")
    action: dict[str, str | None] = {}
    for field, value in raw.items():
        if value is not None and (not isinstance(value, str) or value not in vocabulary.get(field, set())):
            raise ValueError(f"{field} names a value outside the game-pack vocabulary")
        action[field] = value
    return action


def _finite_number(raw: Any, name: str) -> float:
    if not isinstance(raw, (int, float)) or not isfinite(float(raw)):
        raise ValueError(f"{name} must be a finite number")
    return float(raw)
