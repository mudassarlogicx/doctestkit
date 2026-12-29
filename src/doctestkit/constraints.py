"""Deterministic cross-field rules for structured document output."""
from __future__ import annotations
from decimal import Decimal
from .matching import decimal_value, date_value, matches

def tolerance_value(value):
    if value is None:
        return Decimal(0)
    parsed = decimal_value(value)
    if parsed is None or parsed < 0:
        raise ValueError("tolerance must be a non-negative plain decimal")
    return parsed

def field_matches(expected, actual, matcher, tolerance=None):
    if matcher == "decimal" and tolerance is not None and expected is not None and actual is not None:
        a, b = decimal_value(expected), decimal_value(actual)
        return a is not None and b is not None and abs(a-b) <= tolerance_value(tolerance)
    return matches(expected, actual, matcher)

def evaluate_constraint(constraint, result):
    fields = result.fields
    values = [fields[name].value if name in fields else None for name in constraint.fields]
    if any(v is None for v in values):
        return False
    if constraint.kind in ("equal", "different"):
        same = matches(values[0], values[1], "exact")
        return same if constraint.kind == "equal" else not same
    if constraint.kind == "date_order":
        dates = [date_value(v) for v in values]
        return all(v is not None for v in dates) and dates[0] <= dates[1]
    nums = [decimal_value(v) for v in values]
    if any(v is None for v in nums):
        return False
    if constraint.kind == "less_equal":
        return nums[0] <= nums[1]
    if constraint.kind == "sum_equals":
        return abs(sum(nums[:-1])-nums[-1]) <= tolerance_value(constraint.tolerance)
    raise ValueError("unknown constraint kind")
