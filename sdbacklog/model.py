"""Loading: the tickets exported from the service desk tool (tickets.csv), the resolver groups with their owner, kind and
people (groups.csv), optionally the reassignments between groups (handoffs.csv), and the review settings
(settings.json). Forgiving column names (Jira Service Management, ServiceNow and generic exports), into one list of
tickets. tickets.csv is required."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

TICKET_ALIASES = {
    "number": ["Number", "Key", "Issue key", "Ticket", "ID", "Id"],
    "kind": ["Type", "Issue Type", "Ticket type", "sys_class_name", "Class"],
    "priority": ["Priority"],
    "state": ["State", "Status"],
    "hold": ["On hold reason", "Hold reason", "Pending reason", "Waiting for"],
    "group": ["Assignment group", "Group", "Assigned group", "Team", "Queue"],
    "assignee": ["Assigned to", "Assignee"],
    "category": ["Category", "Request type", "Subcategory", "Component"],
    "service": ["Service", "Business service", "Affected service", "Configuration item", "CI"],
    "opened": ["Opened", "Created", "Opened at", "sys_created_on"],
    "updated": ["Updated", "Last updated", "sys_updated_on"],
    "resolved": ["Resolved", "Resolved at", "Resolution date", "Closed", "Closed at"],
    "reassign": ["Reassignment count", "Reassignments", "Group changes"],
    "reopen": ["Reopen count", "Reopens", "Reopened"],
    "site": ["Location", "Site", "Office"],
}
GROUP_ALIASES = {"group": ["Group", "Assignment group", "Name", "Team"], "owner": ["Owner", "Manager", "Lead"],
                 "kind": ["Kind", "Type", "Sourcing"], "people": ["People", "Headcount", "Agents", "FTE"], "supplier": ["Supplier", "Vendor", "Partner"]}
HANDOFF_ALIASES = {"number": ["Number", "Ticket", "Key"], "from": ["From", "From group", "Old group"], "to": ["To", "To group", "New group"],
                   "at": ["At", "When", "Changed", "Date"]}
FILES = {"tickets.csv": "Tickets", "groups.csv": "Resolver groups", "handoffs.csv": "Handoffs"}
OPEN_WORDS = ("new", "open", "progress", "assigned", "hold", "pending", "waiting", "awaiting", "triage", "work")
DONE_WORDS = ("resolved", "closed", "done", "cancel", "complete", "fulfilled")


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def parse_dt(v) -> datetime | None:
    s = str(v or "").strip().replace("Z", "")
    if "." in s and ("T" in s or ":" in s):
        s = s.split(".")[0]
    s = re.sub(r"[+-]\d\d:?\d\d$", "", s) if "T" in s else s
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d", "%d/%m/%Y",
                "%d/%b/%y %I:%M %p"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def priority(v) -> int:
    """'1 - Critical', 'P2', 'High', 'Highest' -> 1..4 (4 when unknown)."""
    t = _norm(v)
    m = re.search(r"\b[p]?([1-5])\b", t)
    if m:
        return min(int(m.group(1)), 4)
    for word, n in (("critical", 1), ("highest", 1), ("high", 2), ("medium", 3), ("moderate", 3), ("low", 4), ("planning", 4)):
        if word in t:
            return n
    return 4


def kind(v) -> str:
    t = _norm(v)
    return "Request" if any(w in t for w in ("request", "req", "ritm", "task", "service")) else "Incident"


def is_open(state: str) -> bool:
    t = _norm(state)
    if any(w in t for w in DONE_WORDS):
        return False
    return any(w in t for w in OPEN_WORDS) or not t


def _int(v) -> int:
    try:
        return int(float(str(v).strip() or 0))
    except ValueError:
        return 0


@dataclass
class Ticket:
    number: str
    kind: str                      # Incident or Request
    priority: int                  # 1 (critical) to 4
    state: str
    group: str
    opened: datetime
    updated: datetime | None = None
    resolved: datetime | None = None
    hold: str = ""                 # why it is on hold, if it is
    assignee: str = ""
    category: str = ""
    service: str = ""
    reassign: int = 0
    reopen: int = 0
    site: str = ""

    @property
    def open(self) -> bool:
        return is_open(self.state) and self.resolved is None

    @property
    def on_hold(self) -> bool:
        t = _norm(self.state)
        return bool(self.hold) or any(w in t for w in ("hold", "pending", "waiting", "awaiting"))


@dataclass
class Group:
    name: str
    owner: str = ""
    kind: str = "internal"         # internal, vendor or offshore
    people: int = 0
    supplier: str = ""


@dataclass
class Settings:
    organisation: str = "Your organisation"
    review: datetime = field(default_factory=datetime.now)
    sla_hours: dict = field(default_factory=lambda: {"1": 4, "2": 24, "3": 120, "4": 240})   # resolution target per priority
    age_bands: list = field(default_factory=lambda: [7, 30, 90])
    flow_weeks: int = 12            # weeks of inflow and outflow in the report
    growth_weeks: int = 4           # inflow above outflow this many weeks in a row: the backlog is growing
    growth_red_pct: float = 10.0    # ...and RED when it grew more than this % of today's backlog in those weeks
    ageing_amber_pct: float = 25.0  # share of a group's open tickets older than 30 days
    ageing_red_pct: float = 40.0
    old_days: int = 90
    no_update_days: int = 7         # open, not on hold, untouched this long
    hold_days: int = 10             # waiting for the user this long
    unassigned_hours: int = 24
    bounce: int = 3                 # reassignments for a ticket to count as bouncing
    bounce_min: int = 10            # ...and this many bouncing tickets to report it
    reopen_pct: float = 8.0         # share of a group's resolutions in the last 30 days that came back
    reopen_min: int = 20            # resolutions needed to judge the rate
    repeat_incidents: int = 15      # incidents with the same category and service in 30 days...
    spike_factor: float = 2.0       # ...and this many times their usual month: a problem to open
    repeat_requests: int = 40       # requests of the same type in 4 weeks: something to automate
    load_factor: float = 1.6        # open tickets per person this many times the median
    score_amber: float = 85.0
    score_red: float = 70.0
    previous_score: float | None = None
    owners: dict = field(default_factory=lambda: {"desk": "Service desk lead", "itsm": "ITSM process owner", "problem": "Problem manager"})


@dataclass
class Data:
    tickets: list[Ticket]
    groups: dict[str, Group] = field(default_factory=dict)
    handoffs: list[dict] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    sources: dict = field(default_factory=dict)


def _read(path: Path) -> list[dict]:
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
    head = text.splitlines()[0] if text else ""
    delim = "," if head.count(",") >= head.count(";") else ";"
    return list(csv.DictReader(text.splitlines(), delimiter=delim))


def _rows(path: Path, aliases: dict) -> list[dict]:
    rows = _read(path)
    fields = list(rows[0].keys()) if rows else []
    lower = {_norm(f): f for f in fields if f}
    pick = {}
    for k, names in aliases.items():
        for n in names:
            if _norm(n) in lower:
                pick[k] = lower[_norm(n)]
                break
    return [{k: str(r.get(col) or "").strip() for k, col in pick.items()} for r in rows]


def _settings(path: Path) -> Settings:
    s = Settings()
    if not path.exists():
        return s
    for k, v in json.loads(path.read_text(encoding="utf-8")).items():
        if k == "review":
            s.review = parse_dt(v) or s.review
        elif k in ("owners", "sla_hours") and isinstance(v, dict):
            getattr(s, k).update({str(a): b for a, b in v.items()})
        elif hasattr(s, k):
            setattr(s, k, v)
    return s


def load(folder: Path) -> Data:
    folder = Path(folder)
    f = folder / "tickets.csv"
    if not f.exists():
        raise FileNotFoundError(f"{f} not found: see docs/data-format.md")
    d = Data(tickets=[], settings=_settings(folder / "settings.json"))
    for r in _rows(f, TICKET_ALIASES):
        opened = parse_dt(r.get("opened"))
        if not r.get("number") or opened is None:
            continue
        resolved = parse_dt(r.get("resolved"))
        state = r.get("state", "")
        if resolved and is_open(state) and _norm(state):
            resolved = None          # reopened: the old resolution date does not count
        d.tickets.append(Ticket(r["number"], kind(r.get("kind")), priority(r.get("priority")), state, r.get("group") or "(no group)", opened,
                                parse_dt(r.get("updated")), resolved, r.get("hold", ""), r.get("assignee", ""), r.get("category", ""),
                                r.get("service", ""), _int(r.get("reassign")), _int(r.get("reopen")), r.get("site", "")))
    g = folder / "groups.csv"
    if g.exists():
        for r in _rows(g, GROUP_ALIASES):
            if r.get("group"):
                k = _norm(r.get("kind"))
                d.groups[r["group"]] = Group(r["group"], r.get("owner", ""), "vendor" if "vendor" in k or "supplier" in k or "partner" in k
                                             else "offshore" if "offshore" in k or "nearshore" in k else "internal", _int(r.get("people")), r.get("supplier", ""))
    for t in d.tickets:
        d.groups.setdefault(t.group, Group(t.group))
    h = folder / "handoffs.csv"
    if h.exists():
        d.handoffs = [{"number": r["number"], "from": r.get("from", ""), "to": r.get("to", ""), "at": parse_dt(r.get("at"))}
                      for r in _rows(h, HANDOFF_ALIASES) if r.get("number") and r.get("from") and r.get("to")]
    d.sources = {"tickets.csv": len(d.tickets)}
    if g.exists():
        d.sources["groups.csv"] = sum(1 for x in d.groups.values() if x.owner or x.people)
    if h.exists():
        d.sources["handoffs.csv"] = len(d.handoffs)
    return d
