"""The plan as a CSV file, a calendar file and a message for each person."""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import date, datetime, timedelta, timezone

from .model import Scenario


def _start(s: Scenario) -> date:
    try:
        return date.fromisoformat(s.start_date)
    except ValueError:
        return date.today()


def when(s: Scenario, hour: float) -> datetime:
    return datetime.combine(_start(s), datetime.min.time()) + timedelta(hours=hour)


def to_csv(s: Scenario, plan: list[dict]) -> str:
    names = {t.task_id: t for t in s.tasks}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["task_id", "name", "people", "start", "end", "start_h", "end_h", "deadline_h", "late_h"])
    for r in sorted(plan, key=lambda r: r["start_h"]):
        t = names[r["task_id"]]
        w.writerow([t.task_id, _safe(t.label), "|".join(r["people"]), when(s, r["start_h"]).isoformat(" ", "minutes"),
                    when(s, r["end_h"]).isoformat(" ", "minutes"), f"{r['start_h']:g}", f"{r['end_h']:g}",
                    f"{t.deadline_h:g}", f"{max(0, r['end_h'] - t.deadline_h):g}"])
    return out.getvalue()


def _safe(text: str) -> str:
    return "'" + text if text[:1] in "=+-@" else text        # a spreadsheet would run it as a formula


def _fold(line: str) -> str:
    """Calendar files allow 75 bytes on a line."""
    out, now = [], ""
    for ch in line:
        if len((now + ch).encode()) > 73:
            out.append(now)
            now = " "
        now += ch
    return "\r\n".join(out + [now])


def _text(x: str) -> str:
    return x.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(s: Scenario, plan: list[dict], person: str | None = None) -> str:
    names = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p.label for p in s.people}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Muhurat//EN"]
    for r in plan:
        if person and person not in r["people"]:
            continue
        t = names[r["task_id"]]
        for n, (a, b) in enumerate(r["segments"]):
            uid = hashlib.sha256(f"{s.name}|{t.task_id}|{n}|{person}".encode()).hexdigest()[:24]
            lines += ["BEGIN:VEVENT", f"UID:{uid}@muhurat", f"DTSTAMP:{stamp}",
                      f"DTSTART:{when(s, a):%Y%m%dT%H%M%S}", f"DTEND:{when(s, b):%Y%m%dT%H%M%S}",
                      f"SUMMARY:{_text(t.label)}",
                      f"DESCRIPTION:{_text('With ' + ', '.join(people[p] for p in r['people']))}"]
            if t.place:
                lines.append(f"LOCATION:{_text(t.place)}")
            lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(map(_fold, lines)) + "\r\n"


def message(s: Scenario, plan: list[dict], person: str) -> str:
    """A short text to send to one person, sorted by time."""
    names = {t.task_id: t for t in s.tasks}
    people = {p.res_id: p.label for p in s.people}
    rows = [(a, b, r) for r in plan if person in r["people"] for a, b in r["segments"]]
    if not rows:
        return f"{people[person]}, there is nothing for you in this plan."
    lines, today = [f"{people[person]}, your work for {s.name}:"], None
    for a, b, r in sorted(rows, key=lambda x: x[0]):
        day = when(s, a).date()
        if day != today:
            lines += ["", f"{day:%A} {day.day} {day:%B}" if s.start_date else f"Day {int(a // 24) + 1}"]
            today = day
        t = names[r["task_id"]]
        line = f"{when(s, a):%H:%M} to {when(s, b):%H:%M}  {t.label}"
        if t.place:
            line += f" ({t.place})"
        others = [people[p] for p in r["people"] if p != person]
        if others:
            line += f", with {' and '.join(others)}"
        lines.append(line)
    return "\n".join(lines)
