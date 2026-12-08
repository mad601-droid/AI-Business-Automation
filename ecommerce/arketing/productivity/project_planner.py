#!/usr/bin/env python3
"""
Task & Project Planning Assistant
Part of AI-Business-Automation (MIT License)

Turns a goal (or your own task list) into a dependency-aware schedule for one
person: what to do each day, when each task finishes, and whether the deadline
is realistic. Zero dependencies (standard library only).

Two ways to get tasks:
  * --goal "..."   Claude breaks the goal into tasks (needs ANTHROPIC_API_KEY),
                   or built-in placeholder tasks are used offline. Edit the
                   estimates, they are only a starting point.
  * --input FILE   Your own CSV with columns:
                   id, title, hours, priority (high/medium/low), depends_on (; separated), due

Scheduling rules: dependencies first, then priority, then due date. Work is
spread over working days at --hours-per-day, and a --buffer percentage is added
to every estimate because estimates are usually optimistic.

Examples:
  python project_planner.py --goal "Launch my online store" --deadline 2027-01-31 \
      --hours-per-day 3 --output plan.md

  python project_planner.py --input sample_tasks.csv --start 2026-12-14 --output plan.ics
"""
import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
PRIORITY_NAMES = {1: "high", 2: "medium", 3: "low"}

TEMPLATE = [
    ("Define scope, success criteria and constraints", 2, 1, []),
    ("Research and gather requirements", 3, 1, [1]),
    ("Break the work into milestones", 2, 1, [1]),
    ("Prepare tools, accounts and resources", 2, 2, [2, 3]),
    ("Build or produce the first version of: {goal}", 8, 1, [4]),
    ("Review progress against the plan", 1, 2, [5]),
    ("Test, collect feedback and fix issues", 4, 1, [5]),
    ("Polish and finalise deliverables", 3, 2, [7]),
    ("Launch or deliver and tell people about it", 2, 1, [8]),
    ("Retrospective: capture lessons and next steps", 1, 3, [9]),
]


# ------------------------------------------------------------------- parsing
def parse_date(text):
    return datetime.strptime(text.strip(), "%Y-%m-%d").date()


def parse_priority(value):
    v = str(value or "").strip().lower()
    if v in ("1", "high", "h"):
        return 1
    if v in ("3", "low", "l"):
        return 3
    return 2


def normalise(raw, position):
    deps = raw.get("depends_on") or []
    if isinstance(deps, str):
        deps = [d.strip() for d in re.split(r"[;,]", deps) if d.strip()]
    due = raw.get("due")
    return {
        "id": str(raw.get("id") or position).strip(),
        "title": str(raw.get("title") or "").strip(),
        "hours": float(raw.get("hours") or 0),
        "priority": parse_priority(raw.get("priority")),
        "depends_on": [str(d) for d in deps],
        "due": parse_date(due) if due and str(due).strip() else None,
    }


def load_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [normalise(r, i) for i, r in enumerate(csv.DictReader(f), 1)]


def validate(tasks):
    if not tasks:
        raise ValueError("no tasks found")
    ids = [t["id"] for t in tasks]
    if len(set(ids)) != len(ids):
        raise ValueError("task ids must be unique")
    for t in tasks:
        if not t["title"]:
            raise ValueError(f"task {t['id']} has no title")
        if t["hours"] <= 0:
            raise ValueError(f"task {t['id']} needs hours greater than 0")
        for d in t["depends_on"]:
            if d not in ids:
                raise ValueError(f"task {t['id']} depends on unknown id '{d}'")
            if d == t["id"]:
                raise ValueError(f"task {t['id']} depends on itself")


# --------------------------------------------------------------- task source
def offline_tasks(goal):
    return [normalise({"id": i, "title": title.format(goal=goal), "hours": h,
                       "priority": p, "depends_on": deps}, i)
            for i, (title, h, p, deps) in enumerate(TEMPLATE, 1)]


def call_ai(prompt):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    body = json.dumps({
        "model": DEFAULT_MODEL, "max_tokens": 2000,
        "system": "You are an experienced project manager. Give realistic estimates.",
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST", headers={
        "content-type": "application/json", "x-api-key": key,
        "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.load(resp)
    return "".join(b.get("text", "") for b in data.get("content", []))


def ai_tasks(goal, hours_per_day):
    prompt = (
        f"Goal: {goal}\nThe person can work about {hours_per_day} focused hours per day.\n"
        "Break this goal into 8-15 concrete tasks in a sensible order. Return ONLY a JSON "
        "array of objects with keys: id (string, '1','2',...), title, hours (realistic "
        "number), priority ('high','medium' or 'low'), depends_on (array of ids)."
    )
    text = re.sub(r"^```(?:json)?|```$", "", call_ai(prompt).strip(), flags=re.MULTILINE)
    tasks = [normalise(r, i) for i, r in enumerate(json.loads(text), 1)]
    validate(tasks)
    return tasks


# ---------------------------------------------------------------- scheduling
def schedule(tasks, start, hours_per_day, workdays, skip, buffer):
    by_id = {t["id"]: t for t in tasks}
    pos = {t["id"]: i for i, t in enumerate(tasks)}
    dependents = {t["id"]: [] for t in tasks}
    indegree = {t["id"]: len(t["depends_on"]) for t in tasks}
    for t in tasks:
        for d in t["depends_on"]:
            dependents[d].append(t["id"])

    ready = [i for i in indegree if indegree[i] == 0]
    order = []
    while ready:
        ready.sort(key=lambda i: (by_id[i]["priority"], by_id[i]["due"] or date.max, pos[i]))
        current = ready.pop(0)
        order.append(current)
        for n in dependents[current]:
            indegree[n] -= 1
            if indegree[n] == 0:
                ready.append(n)
    if len(order) != len(tasks):
        stuck = [i for i in indegree if i not in order]
        raise ValueError(f"circular dependency involving tasks: {', '.join(stuck)}")

    def is_workday(d):
        return d.weekday() in workdays and d not in skip

    def next_workday(d):
        d += timedelta(days=1)
        while not is_workday(d):
            d += timedelta(days=1)
        return d

    day = start if is_workday(start) else next_workday(start)
    left = hours_per_day
    days = {}
    for tid in order:
        t = by_id[tid]
        need = round(t["hours"] * (1 + buffer), 2)
        t["scheduled_hours"] = need
        first = last = None
        while need > 1e-9:
            if left <= 1e-9:
                day, left = next_workday(day), hours_per_day
            take = min(left, need)
            days.setdefault(day, []).append((tid, round(take, 2)))
            first, last = first or day, day
            left -= take
            need -= take
        t["start"], t["end"] = first, last
    return [by_id[i] for i in order], days, dependents


def analyse(tasks, days, dependents, deadline, hours_per_day):
    warnings = []
    finish = max(t["end"] for t in tasks)
    if deadline and finish > deadline:
        over = round(sum(h for d, blocks in days.items() if d > deadline for _, h in blocks), 2)
        warnings.append(f"Finish date {finish} is after the deadline {deadline}: "
                        f"{over}h of work falls after it.")
        cuts, saved = [], 0.0
        for t in sorted(tasks, key=lambda t: (-t["priority"], -t["hours"])):
            if saved >= over:
                break
            if t["priority"] >= 2 and not dependents[t["id"]]:
                cuts.append(t)
                saved += t["scheduled_hours"]
        if saved >= over and cuts:
            names = "; ".join(f"{t['title']} ({t['scheduled_hours']:g}h)" for t in cuts)
            warnings.append(f"To fit, consider deferring: {names}.")
        else:
            warnings.append("Deferring low-priority tasks is not enough on its own. Extend the "
                            "deadline, add hours per day, or reduce scope.")
    for t in tasks:
        if t["due"] and t["end"] > t["due"]:
            warnings.append(f"Task '{t['title']}' ends {t['end']}, after its due date {t['due']}.")
        if t["hours"] > 2 * hours_per_day:
            warnings.append(f"Task '{t['title']}' is {t['hours']:g}h. Consider splitting it "
                            "into smaller tasks.")
    return finish, warnings


# ------------------------------------------------------------------ output
def fmt(d):
    return d.strftime("%a %d %b %Y")


def render_markdown(title, tasks, days, finish, warnings, a):
    total = sum(t["hours"] for t in tasks)
    scheduled = sum(t["scheduled_hours"] for t in tasks)
    out = [f"# Project plan: {title}\n",
           f"- **Start:** {fmt(min(days))}",
           f"- **Estimated finish:** {fmt(finish)}"
           + (f" (deadline {fmt(a.deadline_date)})" if a.deadline_date else ""),
           f"- **Work:** {total:g}h estimated, {scheduled:g}h with {a.buffer:g}% buffer",
           f"- **Capacity:** {a.hours_per_day:g}h per working day\n"]
    if warnings:
        out += ["## Warnings\n"] + [f"- {w}" for w in warnings] + [""]
    out += ["## Task schedule\n",
            "| # | Task | Priority | Est. hours | Depends on | Start | End |",
            "|---|---|---|---|---|---|---|"]
    for t in tasks:
        out.append(f"| {t['id']} | {t['title']} | {PRIORITY_NAMES[t['priority']]} | "
                   f"{t['hours']:g} | {', '.join(t['depends_on']) or '-'} | "
                   f"{t['start'].isoformat()} | {t['end'].isoformat()} |")
    titles = {t["id"]: t["title"] for t in tasks}
    out += ["", "## Daily plan\n"]
    for d in sorted(days):
        blocks = days[d]
        out.append(f"**{fmt(d)}** ({sum(h for _, h in blocks):g}h)")
        out += [f"- {titles[i]}: {h:g}h" for i, h in blocks]
        out.append("")
    first = [t["title"] for t in tasks[:3]]
    out += ["## Start here\n"] + [f"{n}. {t}" for n, t in enumerate(first, 1)]
    return "\n".join(out) + "\n"


def ics_escape(text):
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def render_ics(title, tasks):
    stamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//AI-Business-Automation//Project Planner//EN"]
    for t in tasks:
        desc = "%s | %gh | priority %s" % (title, t["hours"], PRIORITY_NAMES[t["priority"]])
        lines += ["BEGIN:VEVENT", f"UID:task-{t['id']}-{t['start']:%Y%m%d}@ai-business-automation",
                  f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{t['start']:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{t['end'] + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{ics_escape(t['title'])}",
                  f"DESCRIPTION:{ics_escape(desc)}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def save(path, title, tasks, days, finish, warnings, a):
    if path.endswith(".json"):
        data = {"title": title, "finish": finish.isoformat(), "warnings": warnings,
                "tasks": [{**t, "due": t["due"] and t["due"].isoformat(),
                           "start": t["start"].isoformat(), "end": t["end"].isoformat(),
                           "priority": PRIORITY_NAMES[t["priority"]]} for t in tasks],
                "days": {d.isoformat(): [{"task": i, "hours": h} for i, h in b]
                         for d, b in sorted(days.items())}}
        content = json.dumps(data, indent=2, ensure_ascii=False)
    elif path.endswith(".ics"):
        content = render_ics(title, tasks)
    elif path.endswith(".csv"):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "title", "priority", "hours", "depends_on", "start", "end"])
            for t in tasks:
                w.writerow([t["id"], t["title"], PRIORITY_NAMES[t["priority"]], t["hours"],
                            ";".join(t["depends_on"]), t["start"], t["end"]])
        print(f"Saved plan to {path}")
        return
    else:
        content = render_markdown(title, tasks, days, finish, warnings, a)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    print(f"Saved plan to {path}")


# --------------------------------------------------------------------- CLI
def build_parser():
    ap = argparse.ArgumentParser(description="Plan a project into a daily schedule.")
    ap.add_argument("--goal", help="What you want to achieve")
    ap.add_argument("--input", help="CSV of your own tasks")
    ap.add_argument("--hours-per-day", type=float, default=4, help="Focused hours per workday")
    ap.add_argument("--start", help="Start date YYYY-MM-DD (default: today)")
    ap.add_argument("--deadline", help="Deadline YYYY-MM-DD")
    ap.add_argument("--buffer", type=float, default=15, help="Percent added to every estimate")
    ap.add_argument("--include-weekends", action="store_true")
    ap.add_argument("--skip-dates", nargs="*", default=[], help="Holidays or days off, YYYY-MM-DD")
    ap.add_argument("--offline", action="store_true", help="Skip AI, use placeholder tasks")
    ap.add_argument("--output", help="Save as .md, .json, .csv or .ics (calendar)")
    return ap


def main():
    a = build_parser().parse_args()
    if not a.goal and not a.input:
        sys.exit("Error: provide --goal, --input, or both.")
    if a.hours_per_day <= 0 or a.buffer < 0:
        sys.exit("Error: hours per day must be > 0 and buffer must be >= 0.")
    try:
        start = parse_date(a.start) if a.start else date.today()
        a.deadline_date = parse_date(a.deadline) if a.deadline else None
        skip = {parse_date(d) for d in a.skip_dates}
        if a.input:
            tasks = load_csv(a.input)
            validate(tasks)
        else:
            tasks = None
            if not a.offline:
                try:
                    tasks = ai_tasks(a.goal, a.hours_per_day)
                except Exception as exc:  # noqa: BLE001 - fall back to placeholders
                    print(f"[info] AI unavailable ({exc}); using placeholder tasks. "
                          "Edit the estimates.", file=sys.stderr)
            tasks = tasks or offline_tasks(a.goal)
        workdays = set(range(7)) if a.include_weekends else set(range(5))
        ordered, days, dependents = schedule(tasks, start, a.hours_per_day, workdays,
                                             skip, a.buffer / 100)
    except (ValueError, OSError) as exc:
        sys.exit(f"Error: {exc}")

    finish, warnings = analyse(ordered, days, dependents, a.deadline_date, a.hours_per_day)
    title = a.goal or os.path.splitext(os.path.basename(a.input))[0]
    if a.output:
        save(a.output, title, ordered, days, finish, warnings, a)
    else:
        print(render_markdown(title, ordered, days, finish, warnings, a))


if __name__ == "__main__":
    main()
