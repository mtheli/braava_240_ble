#!/usr/bin/env python3
"""Offline test for the list of missions, with two answers of a real robot."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from custom_components.braava_240_ble.missions import (
    describe, last_mission, merge_missions, sessions_between,
)
from custom_components.braava_240_ble.parser import parse_app_data

FIRST = bytes.fromhex(
    "0f5396 7b11211126000000 7a12011123000000 7914011"
    "12c000000 781501112e000000 7716011124000000 761201112d000000"
    "7516011120000000 7401042206000000 7300041100000000 7200041100000000".replace(" ", "")
)
SECOND = bytes.fromhex(
    "0f53d5 7c14011124000000 7b11211126000000 7a12011123000000 7914011"
    "12c000000 781501112e000000 7716011124000000 761201112d000000"
    "7516011120000000 7401042206000000 7300041100000000".replace(" ", "")
)
END = "2026-12-27T10:18:00+00:00"

first, second = parse_app_data(FIRST), parse_app_data(SECOND)
assert len(first) == len(second) == 10
assert [m["area"] for m in first] == [38, 35, 44, 46, 36, 45, 32, 6, 0, 0]
assert first[0]["virtual_wall"] and not second[0]["virtual_wall"]
assert parse_app_data(FIRST[:-1]) is None
assert parse_app_data(FIRST[:2] + b"\x00" + FIRST[3:]) is None

# First contact: ten missions, none with a time
kept, added = merge_missions([], first, None, False)
assert added == 10 and not any(m["ended"] for m in kept)

# One mission later: one more, with its time; the kept list is not changed
newer, added = merge_missions(kept, second, END, True)
assert added == 1 and len(newer) == 11 and len(kept) == 10
assert newer[0]["ended"] == END and newer[1]["ended"] is None
assert merge_missions(newer, second, END, True) == (newer, 0)

# After a reconnect the time is used only for a single new mission
assert merge_missions(kept, second, END, False)[0][0]["ended"] == END
assert merge_missions(kept[1:], second, END, False)[0][0]["ended"] is None

# Seen running, but not its end: start plus duration
START = "2026-12-27T09:57:30+00:00"
assert merge_missions(kept, second, None, False, START)[0][0]["ended"] == "2026-12-27T10:17:30+00:00"
assert merge_missions(kept[1:], second, None, False, START)[0][0]["ended"] is None

# The number is one byte and wraps
wrapped = [{**second[0], "number": 0, "raw": "0014011124000000"}, *second[:9]]
assert merge_missions(newer, wrapped, END, True)[1] == 1

# A mission of 0 minutes is reported as success, but is no cleaning
empty = first[8]
assert empty["reason"] == 17 and not describe(empty)["completed"]
assert last_mission([empty, *newer])["number"] == 124
assert describe(newer[0])["completed"]
assert describe(first[7])["result"] == "terminated_by_user"
assert not describe(first[7])["completed"]

# Action: only missions with a time
every = sessions_between(newer, None, None)
assert len(every) == 1 and every[0]["start"] == "2026-12-27T09:58:00+00:00"

print("Missions: all checks passed")
