"""Tests for diag.params.effective_value."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag.params import ParamDef, ParamValueError, effective_value


def _p(type_: str, **kw) -> ParamDef:
    return ParamDef(name="Param.X", type=type_, size=4, offset=0, default=0, **kw)


def test_scaled_uint16() -> None:
    p = _p("uint16_t", scaling=0.09765625, min=0.0, max=100.0)
    assert effective_value(p, 0.05) == pytest.approx(0.09765625)
    assert effective_value(p, 1.56) == pytest.approx(1.5625)
    assert effective_value(p, 1.5625) == pytest.approx(1.5625)


def test_float_value() -> None:
    assert effective_value(_p("float"), 0.5) == 0.5


def test_int_rounds_half_away_from_zero() -> None:
    assert effective_value(_p("uint16_t"), 1.5) == 2
    assert effective_value(_p("int16_t"), -1.5) == -2


def test_scaling_offset() -> None:
    p = _p("uint8_t", scaling=0.5, scaling_offset=10.0)
    assert effective_value(p, 10.3) == pytest.approx(10.5)


def test_out_of_range() -> None:
    p = _p("uint16_t", scaling=0.5, min=0.0, max=100.0)
    with pytest.raises(ParamValueError):
        effective_value(p, 101)
    with pytest.raises(ParamValueError):
        effective_value(_p("uint8_t"), 300)
    with pytest.raises(ParamValueError):
        effective_value(_p("uint8_t"), "abc")
