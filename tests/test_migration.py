"""Tests for parameter layout migration (diag.params.migrate_values)."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag.params import ParamSchema, migrate_values

CFG_DIR = Path(__file__).parents[1] / "custom_components/fan_master/paramcfg"


def _schema(device: int, h: str) -> ParamSchema:
    return ParamSchema.from_config(
        json.loads((CFG_DIR / f"ecu{device}_{h}.json").read_text("utf-8"))
    )


def test_master_clock_rename() -> None:
    old, new = _schema(11, "b0e7550e"), _schema(11, "e868808c")
    vals = old.defaults()
    vals["Param.BSW.NTP.SummertimeSetting"] = 0
    vals["Param.ASW.Slaves.RFHC.DeviceName[0]"] = "Bad"
    vals["Param.ASW.Slaves.RFHC.DeviceEnabled[0]"] = True
    r = migrate_values(old, vals, new)
    assert len(r.values) == len(new.parameters) == 81
    assert r.renamed == [
        ("Param.BSW.NTP.SummertimeSetting", "Param.BSW.Clock.SummertimeSetting")
    ]
    assert len(r.taken) == 80
    assert not r.new_defaults
    assert not r.dropped
    assert not r.reset_invalid
    assert r.values["Param.BSW.Clock.SummertimeSetting"] == 0
    assert r.values["Param.ASW.Slaves.RFHC.DeviceName[0]"] == "Bad"
    assert r.values["Param.ASW.Slaves.RFHC.DeviceEnabled[0]"] is True
    # value survives a block round trip
    assert new.parse_block(new.build_block(r.values)) == r.values
    json.dumps(r.to_dict())


def test_master_appl_to_bsw_asw() -> None:
    old, new = _schema(11, "4e8c0878"), _schema(11, "b0e7550e")
    vals = old.defaults()
    vals["Param.APPL.NTP.TimeServerAddress"] = "example.org"
    r = migrate_values(old, vals, new)
    assert len(r.taken) + len(r.renamed) == 81
    assert not r.new_defaults
    assert not r.dropped
    assert not r.reset_invalid
    assert r.values["Param.BSW.NTP.TimeServerAddress"] == "example.org"


def test_slave_appl_to_asw() -> None:
    old, new = _schema(9, "b573c54a"), _schema(9, "3e14372c")
    r = migrate_values(old, old.defaults(), new)
    assert len(r.taken) + len(r.renamed) == 85
    assert not r.new_defaults
    assert not r.dropped
    assert not r.reset_invalid


def test_slave_new_param() -> None:
    old, new = _schema(9, "dd2194ab"), _schema(9, "b573c54a")
    r = migrate_values(old, old.defaults(), new)
    assert r.new_defaults == ["Param.APPL.FAN.Regulator.Enabled"]
    assert not r.dropped


def test_master_old_layout_gets_new_defaults() -> None:
    old, new = _schema(11, "b454caa8"), _schema(11, "4e8c0878")
    r = migrate_values(old, old.defaults(), new)
    assert len(r.values) == 81
    assert len(r.new_defaults) >= 2
    assert not r.dropped
    assert len(r.taken) + len(r.renamed) + len(r.new_defaults) == 81
    assert set(r.values) == {p.name for p in new.parameters}


def _cfg() -> dict:
    return {
        "blockConfig": {
            "CrcValue": {
                "polynom": 0x04C11DB7,
                "init": 0xFFFFFFFF,
                "XorOutput": 0xFFFFFFFF,
                "ReflectedInput": True,
                "ReflectedOutput": True,
                "offset": 20,
                "size": 4,
            },
            "MagicNumber": {"offset": 0, "size": 2, "value": 1},
            "CompatibilityIndex": {"offset": 2, "size": 2, "value": 1},
            "LayoutHash": {"offset": 4, "size": 4, "value": 1},
        },
        "enums": {},
        "parameters": [
            {
                "FullName": "Param.ASW.A.Speed",
                "Type": "uint8_t",
                "Default": 10,
                "Size": 1,
                "Offset": 8,
            },
            {
                "FullName": "Param.ASW.A.Name",
                "Type": "char[8]",
                "Default": "x",
                "Size": 8,
                "Offset": 9,
            },
        ],
    }


def test_invalid_value_reset() -> None:
    cfg_old = _cfg()
    cfg_new = copy.deepcopy(cfg_old)
    cfg_new["parameters"][0]["MaxScaledValue"] = 20
    cfg_new["parameters"][0]["Default"] = 5
    old, new = ParamSchema.from_config(cfg_old), ParamSchema.from_config(cfg_new)
    r = migrate_values(old, {"Param.ASW.A.Speed": 100, "Param.ASW.A.Name": "ok"}, new)
    assert r.values["Param.ASW.A.Speed"] == 5
    assert [x[:2] for x in r.reset_invalid] == [("Param.ASW.A.Speed", 100)]
    assert "max" in r.reset_invalid[0][2]
    assert r.values["Param.ASW.A.Name"] == "ok"
    assert r.taken == ["Param.ASW.A.Name"]


def test_type_mismatch_same_name() -> None:
    cfg_old = _cfg()
    cfg_new = copy.deepcopy(cfg_old)
    cfg_new["parameters"][0] = {
        "FullName": "Param.ASW.A.Speed",
        "Type": "char[4]",
        "Default": "",
        "Size": 4,
        "Offset": 8,
    }
    cfg_new["parameters"][1]["Offset"] = 12
    old, new = ParamSchema.from_config(cfg_old), ParamSchema.from_config(cfg_new)
    r = migrate_values(old, {"Param.ASW.A.Speed": 7}, new)
    assert r.values["Param.ASW.A.Speed"] == ""
    assert r.reset_invalid and r.reset_invalid[0][0] == "Param.ASW.A.Speed"
