"""Small interval-arithmetic helpers used by the geometry checker.

Every dimension in a case file may be written as:

* a plain number  -> exact value
* ``{"nominal": x}`` -> exact value
* ``{"nominal": x, "tol": t}`` -> x +/- t
* ``{"nominal": x, "tol_plus": a, "tol_minus": b}`` -> [x-b, x+a]
* ``[lo, hi]`` -> explicit range

All lengths are millimetres.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float

    def __post_init__(self) -> None:
        if self.lo > self.hi:
            raise ValueError(f"invalid interval: [{self.lo}, {self.hi}]")

    @property
    def nominal(self) -> float:
        return (self.lo + self.hi) / 2.0

    @property
    def is_exact(self) -> bool:
        return abs(self.hi - self.lo) < 1e-12

    def __add__(self, other: "Interval") -> "Interval":
        return Interval(self.lo + other.lo, self.hi + other.hi)

    def __sub__(self, other: "Interval") -> "Interval":
        return Interval(self.lo - other.hi, self.hi - other.lo)

    def neg(self) -> "Interval":
        return Interval(-self.hi, -self.lo)

    def abs(self) -> "Interval":
        """Interval of |x| for x in this interval."""
        if self.lo >= 0:
            return self
        if self.hi <= 0:
            return Interval(-self.hi, -self.lo)
        return Interval(0.0, max(-self.lo, self.hi))

    def __abs__(self) -> "Interval":
        return self.abs()


def parse_dim(value, name: str = "value") -> Interval:
    """Parse a JSON dimension into an :class:`Interval`."""
    if isinstance(value, bool):
        raise ValueError(f"{name}: expected a number, object or [lo, hi]")
    if isinstance(value, (int, float)):
        return Interval(float(value), float(value))
    if isinstance(value, (list, tuple)):
        if len(value) != 2:
            raise ValueError(f"{name}: expected [lo, hi]")
        lo, hi = float(value[0]), float(value[1])
        if lo > hi:
            lo, hi = hi, lo
        return Interval(lo, hi)
    if isinstance(value, dict):
        if "nominal" not in value:
            raise ValueError(f"{name}: tolerance object needs 'nominal'")
        nominal = float(value["nominal"])
        if "tol" in value:
            tol = float(value["tol"])
            return Interval(nominal - tol, nominal + tol)
        if "tol_plus" in value or "tol_minus" in value:
            plus = float(value.get("tol_plus", 0.0))
            minus = float(value.get("tol_minus", 0.0))
            return Interval(nominal - minus, nominal + plus)
        return Interval(nominal, nominal)
    raise ValueError(f"{name}: unsupported dimension value {value!r}")


def parse_number(value, name: str = "value") -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name}: expected a number")
    return float(value)


def r3(x: float) -> float:
    """Round for display/serialisation (0.001 mm)."""
    v = round(float(x), 3)
    return 0.0 if v == 0 else v


def dim_json(dim: Interval) -> dict:
    nominal = (dim.lo + dim.hi) / 2.0
    return {
        "nominal": r3(nominal),
        "lo": r3(dim.lo),
        "hi": r3(dim.hi),
        "tol": r3((dim.hi - dim.lo) / 2.0),
    }
