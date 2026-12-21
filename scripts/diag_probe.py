#!/usr/bin/env python3
"""READ-ONLY live probe of a Fan Master diagnostic port (services 0x22 / 0x19 only)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "custom_components" / "fan_master")
)

from diag import (
    DiagBusyError,
    DiagError,
    DiagPortBusyError,
    DiagSession,
    UdsClient,
    UdsNegativeResponse,
    read_ecu_info,
)


def _fmt(v: object) -> str:
    return "-" if v is None else str(v)


async def _probe(client: UdsClient, dtc: bool) -> None:
    label = "master" if client.subsystem_id == 0 else f"slave {client.subsystem_id}"
    info = await read_ecu_info(client)
    print(f"--- {label} ---")
    for name, val in (
        ("device id", info.device_id),
        (
            "state",
            f"{info.app_state} ({info.app_state_name})"
            if info.app_state is not None
            else None,
        ),
        ("HW version", info.hw_version),
        ("FBL version", info.fbl_version),
        ("APPL version", info.appl_version),
        ("APPL build", info.appl_build),
        ("serial", info.serial),
    ):
        print(f"  {name:<13}{_fmt(val)}")
    if client.subsystem_id == 0:
        for name, did in (("supply mV", 0x0014), ("RTC batt mV", 0x0050)):
            try:
                raw = await client.read_did(did)
                print(
                    f"  {name:<13}{int.from_bytes(raw[:2], 'big')} (raw {raw.hex(' ')})"
                )
            except UdsNegativeResponse as err:
                print(f"  {name:<13}n/a ({err.nrc_name})")
    if dtc:
        try:
            dtcs = await client.read_dtcs()
            print(f"  DTCs         {len(dtcs)}")
            for code, status in dtcs:
                print(f"    0x{code:06X} status 0x{status:02X}")
        except UdsNegativeResponse as err:
            print(f"  DTCs         n/a ({err.nrc_name})")


async def main_async(args: argparse.Namespace) -> int:
    async with DiagSession(args.host, args.port, trace=args.verbose) as s:
        await _probe(s.client(0), args.dtc)
        if args.all_slaves:
            print("Scanning slaves 1..30 (may take ~1 min) ...")
            for n in range(1, 31):
                c = s.client(n, p2=1.0)
                try:
                    await read_ecu_info(c)  # cheap presence check
                except DiagError:
                    continue
                await _probe(c, args.dtc)
        else:
            for n in args.slaves:
                try:
                    await _probe(s.client(n), args.dtc)
                except DiagError as err:
                    print(f"--- slave {n} --- ERROR: {err}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("host")
    ap.add_argument("--port", type=int, default=10000)
    ap.add_argument(
        "--slaves", type=lambda v: [int(x) for x in v.split(",") if x], default=[]
    )
    ap.add_argument(
        "--all-slaves", action="store_true", help="scan slaves 1..30 (~1 min)"
    )
    ap.add_argument("--dtc", action="store_true", help="also read DTCs")
    ap.add_argument("--verbose", "-v", action="store_true", help="show raw frames")
    args = ap.parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING, format="%(message)s"
    )
    try:
        return asyncio.run(main_async(args))
    except DiagPortBusyError as err:
        print(f"PORT BUSY: {err}", file=sys.stderr)
        return 2
    except DiagBusyError as err:
        print(f"BUSY: {err}", file=sys.stderr)
        return 2
    except DiagError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
