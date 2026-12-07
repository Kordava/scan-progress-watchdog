"""Replay worker events and diagnose liveness and page progress independently."""

from dataclasses import dataclass


@dataclass
class ActiveScan:
    """Track a scan's page and the last time it advanced."""

    name: str
    page: int
    progressed_at: int


def integer_at_least(value: object, label: str, minimum: int = 0) -> int:
    """Require an integer of at least the specified minimum."""
    if type(value) is not int or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return value


def inspect(document: object) -> dict:
    """Apply ordered events through the observation time and return one diagnosis."""
    if not isinstance(document, dict) or not isinstance(document.get("events"), list):
        raise ValueError("input must be an object with an events list")
    now = integer_at_least(document.get("now"), "now")
    heartbeat_max_age = integer_at_least(document.get("heartbeat_max_age"), "heartbeat_max_age")
    stall_after = integer_at_least(document.get("stall_after"), "stall_after", minimum=1)
    heartbeat = None
    scan = None
    previous = 0

    for index, event in enumerate(document["events"], 1):
        if not isinstance(event, dict):
            raise ValueError(f"event {index} must be an object")
        at = integer_at_least(event.get("at"), f"event {index} time")
        if not previous <= at <= now:
            raise ValueError(f"event {index} must be in time order and no later than now")
        previous = at

        match event.get("type"):
            case "heartbeat":
                heartbeat = at
            case "start":
                name = event.get("job")
                if scan is not None or not isinstance(name, str) or not name.strip():
                    raise ValueError(f"event {index} must start a named job on an idle worker")
                scan = ActiveScan(name, 0, at)
            case "page":
                page = integer_at_least(event.get("page"), f"event {index} page")
                if scan is None or page < scan.page:
                    raise ValueError(f"event {index} must report a non-decreasing page for an active job")
                if page > scan.page:
                    scan.page = page
                    scan.progressed_at = at
            case "finish":
                if scan is None:
                    raise ValueError(f"event {index} must finish an active job")
                scan = None
            case _:
                raise ValueError(f"event {index} has an unknown type")

    heartbeat_age = None if heartbeat is None else now - heartbeat
    progress_age = None if scan is None else now - scan.progressed_at
    if heartbeat_age is None or heartbeat_age > heartbeat_max_age:
        status = "offline"
    elif progress_age is None:
        status = "idle"
    elif progress_age >= stall_after:
        status = "stalled"
    else:
        status = "running"
    return {
        "status": status,
        "heartbeat_age": heartbeat_age,
        "job": None if scan is None else scan.name,
        "page": None if scan is None else scan.page,
        "progress_age": progress_age,
    }
