"""List of past missions, built from what the robot reports.

The robot keeps its last ten missions, newest first, without any time. A
mission gets its end time when its end was seen over the connection, or when it
was seen running: then the end is its start plus its duration.
"""

from datetime import datetime, timedelta

from homeassistant.util import dt as dt_util

from .const import MISSION_STATUS_MAP, PAD_TYPE_MAP

# Entries kept, newest first
MAX_MISSIONS = 500
# The robot lists ten missions, so a known one is among the newest kept
_COMPARE = 20

MISSION_SUCCESS = 17


def merge_missions(
    known: list[dict],
    read: list[dict],
    ended: str | None,
    seen_live: bool,
    started: str | None = None,
) -> tuple[list[dict], int]:
    """Put the missions not known yet on top of the known ones.

    Compared by their raw bytes: the mission number is one byte and wraps.
    The end time goes to the newest mission. If the connection was lost
    since (not seen_live), only when there is no doubt which one it was; the
    same goes for an end worked out from the start.
    Returns a new list and the number of missions added.
    """
    known_raw = {mission["raw"] for mission in known[:_COMPARE]}
    new: list[dict] = []
    for mission in read:
        if mission["raw"] in known_raw:
            break
        new.append({**mission, "ended": None})
    if new and ended and (seen_live or len(new) == 1):
        new[0]["ended"] = ended
    elif len(new) == 1 and started and new[0]["minutes"] > 0:
        end = dt_util.parse_datetime(started) + timedelta(minutes=new[0]["minutes"])
        new[0]["ended"] = end.isoformat()
    return (new + known)[:MAX_MISSIONS], len(new)


def last_mission(missions: list[dict] | None) -> dict | None:
    """The newest mission that ran at all (a refused start has 0 minutes)."""
    return next((m for m in missions or [] if m["minutes"] > 0), None)


def ended_at(mission: dict) -> datetime | None:
    """End of a mission, None when it was not seen."""
    return dt_util.parse_datetime(mission["ended"]) if mission.get("ended") else None


def result_of(mission: dict) -> str | None:
    """How a mission ended, None for a code without a name."""
    return MISSION_STATUS_MAP.get(mission["reason"])


def describe(mission: dict) -> dict:
    """Details of a mission in readable form. The area is in ft²."""
    return {
        "mission_number": mission["number"],
        "duration_minutes": mission["minutes"],
        "area_ft2": mission["area"],
        "result": result_of(mission) or f"unknown_{mission['reason']}",
        # The robot also reports success for a mission of 0 minutes
        "completed": (
            mission["reason"] == MISSION_SUCCESS
            and mission["minutes"] > 0
            and mission["area"] > 0
        ),
        "pad_type": PAD_TYPE_MAP.get(mission["pad_type"]),
        "virtual_wall": mission["virtual_wall"],
    }


def sessions_between(
    missions: list[dict] | None, start: datetime | None, end: datetime | None
) -> list[dict]:
    """Missions with a known time for the action, oldest first."""
    sessions = []
    for mission in reversed(missions or []):
        ended = ended_at(mission)
        if ended is None:
            continue
        if (start and ended < start) or (end and ended >= end):
            continue
        began = ended - timedelta(minutes=mission["minutes"])
        sessions.append({
            "start": began.isoformat(),
            "end": ended.isoformat(),
            **describe(mission),
        })
    return sessions
