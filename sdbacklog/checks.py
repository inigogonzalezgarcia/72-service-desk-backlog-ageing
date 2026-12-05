"""The review. First the flow: tickets in and out week by week, and whether the backlog is growing. Then age and SLA:
critical tickets past their target, groups whose queue is getting old, and tickets older than three months. Then stuck
tickets: untouched, waiting for the user for weeks, or with nobody assigned, and queues nobody owns. Then handoffs:
tickets passed between groups again and again, and groups whose resolutions come back. Then repeat demand: incidents
that point to a problem and requests that could be automated. Then load per person by team. Each finding has a
severity, an owner and a due date; a score; decisions."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from statistics import median

from .model import Data, Group, Ticket

AREAS = {"flow": "Flow: in and out", "age": "Age and SLA", "stuck": "Stuck tickets", "handoffs": "Handoffs and reopens",
         "demand": "Repeat demand", "load": "Load by team"}
SEV = {"RED": 0, "AMBER": 1}
TICKET_CODES = ("SLA-BREACHED", "OLD-TICKETS", "NO-UPDATE", "HOLD-STALE", "UNASSIGNED", "PING-PONG")


@dataclass
class Finding:
    code: str
    severity: str
    area: str
    subject: str
    text: str
    owner: str = ""
    due: datetime | None = None
    action: str = ""


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    tickets: list[dict] = field(default_factory=list)
    groups: list[dict] = field(default_factory=list)
    flow: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    score: float = 0.0
    status: str = "GREEN"
    open: int = 0


def pl(n: float, word: str, plural: str | None = None) -> str:
    return f"{n:g} {word if n == 1 else plural or word + 's'}"


def _list(xs, n: int = 6) -> str:
    xs = list(xs)
    return ", ".join(xs[:n]) + (f" and {len(xs) - n} more" if len(xs) > n else "")


def pct(a: float, b: float) -> float:
    return round(100 * a / b, 1) if b else 0.0


def age_days(t: Ticket, now: datetime) -> int:
    return (now - t.opened).days


def idle_days(t: Ticket, now: datetime) -> int:
    return (now - (t.updated or t.opened)).days


def breached(t: Ticket, now: datetime, sla: dict) -> bool:
    """Open, not on hold (most tools stop the clock), and past the resolution target for its priority."""
    target = sla.get(str(t.priority))
    return t.open and not t.on_hold and target is not None and (now - t.opened).total_seconds() / 3600 > float(target)


def workday(x: datetime) -> datetime:
    """A due date on a weekend moves to the Monday."""
    while x.weekday() >= 5:
        x += timedelta(days=1)
    return x


def review(d: Data) -> Review:
    s, own = d.settings, d.settings.owners
    rv = Review()
    now = s.review
    today = now.date()
    opn = [t for t in d.tickets if t.open]
    rv.open = len(opn)
    bad = defaultdict(set)
    by_group = defaultdict(list)
    for t in opn:
        by_group[t.group].append(t)

    def add(f: Finding, tickets=()):
        f.due = workday(f.due or datetime.combine(today + timedelta(days=3 if f.severity == "RED" else 14), time(17, 0)))
        rv.findings.append(f)
        for t in tickets:
            bad[t.number].add(f.code)

    def lead(g: str) -> str:
        return d.groups.get(g, Group(g)).owner or own["desk"]

    def who(g: str) -> str:
        x = d.groups.get(g, Group(g))
        return f"{g} ({x.supplier})" if x.supplier else g

    def nums(ts, n=5) -> str:
        ts = sorted(ts, key=lambda t: t.opened)
        return _list((t.number for t in ts), n)

    # --- flow: Monday-to-Sunday weeks, the last one ending at the review
    monday = datetime.combine(today - timedelta(days=today.weekday()), time(0, 0))
    for w in range(s.flow_weeks - 1, -1, -1):
        start, end = monday - timedelta(weeks=w), min(monday - timedelta(weeks=w) + timedelta(days=7), now)
        inflow = sum(1 for t in d.tickets if start <= t.opened < end)
        outflow = sum(1 for t in d.tickets if t.resolved and start <= t.resolved < end)
        backlog = sum(1 for t in d.tickets if t.opened < end and (t.resolved is None or t.resolved >= end))
        rv.flow.append({"week": f"{start:%Y-%m-%d}", "inflow": inflow, "outflow": outflow, "net": inflow - outflow, "backlog": backlog})
    last = rv.flow[-s.growth_weeks:]
    if len(last) == s.growth_weeks and all(x["net"] > 0 for x in last):
        grew = sum(x["net"] for x in last)
        share = pct(grew, rv.open)
        add(Finding("BACKLOG-GROWING", "RED" if share > s.growth_red_pct else "AMBER", "flow", "Whole service desk",
                    f"More tickets came in than were resolved in each of the last {pl(s.growth_weeks, 'week')}: {sum(x['inflow'] for x in last)} in, "
                    f"{sum(x['outflow'] for x in last)} out, {grew} more open ({share} % of today's backlog of {rv.open})",
                    own["desk"], None, "Find which groups and which kinds of ticket drive the growth (tables below) and agree extra capacity or less demand"))

    # --- age and SLA
    crit = sorted((t for t in opn if t.priority <= 2 and breached(t, now, s.sla_hours)), key=lambda t: t.opened)
    for t in crit:
        hrs = (now - t.opened).total_seconds() / 3600
        add(Finding("SLA-BREACHED", "RED", "age", t.number, f"P{t.priority} {t.kind.lower()} in {who(t.group)}"
                    + (f" ({t.category})" if t.category else "") + f", open {hrs / 24:.1f} days against a target of {float(s.sla_hours[str(t.priority)]):g} hours"
                    + ("" if t.assignee else ", and nobody is assigned"), lead(t.group), datetime.combine(today, time(17, 0)),
                    "Escalate it to the group lead today, agree a plan with the user and record it in the ticket"), [t])
    for g, ts in sorted(by_group.items()):
        late = [t for t in ts if t.priority > 2 and breached(t, now, s.sla_hours)]
        if late:
            for t in late:
                bad[t.number].add("SLA-BREACHED")
        older = [t for t in ts if age_days(t, now) > 30]
        share = pct(len(older), len(ts))
        if len(ts) >= 20 and share >= s.ageing_amber_pct:
            add(Finding("AGEING", "RED" if share >= s.ageing_red_pct else "AMBER", "age", g,
                        f"{share} % of the open tickets in {who(g)} are older than 30 days ({len(older)} of {len(ts)})"
                        + (f", and {pl(len(late), 'P3 or P4 ticket')} past target" if late else ""),
                        lead(g), None, "Review them oldest first with the group in one session: resolve, escalate to the owner or close with an explanation"))
        old = [t for t in ts if age_days(t, now) > s.old_days]
        if old:
            add(Finding("OLD-TICKETS", "AMBER", "age", g, f"{pl(len(old), 'ticket')} in {who(g)} older than {s.old_days} days: {nums(old)}; the oldest opened "
                        f"{min(t.opened for t in old):%d %b %Y}", lead(g), None, "Decide each one this week: resolve, turn into a project or problem, or close with the user's agreement"), old)

    # --- stuck tickets
    for g, ts in sorted(by_group.items()):
        quiet = [t for t in ts if not t.on_hold and idle_days(t, now) >= s.no_update_days]
        if quiet:
            x = d.groups.get(g, Group(g))
            add(Finding("NO-UPDATE", "AMBER", "stuck", g, f"{pl(len(quiet), 'open ticket')} in {who(g)} not updated for {s.no_update_days} days or more "
                        f"(the quietest {max(idle_days(t, now) for t in quiet)} days): {nums(quiet)}", lead(g), None,
                        "Raise them in the weekly review with the supplier, with names and dates" if x.kind != "internal" else
                        "Update each with the next step and a date, or reassign it if it is in the wrong queue"), quiet)
        hold = [t for t in ts if t.on_hold and idle_days(t, now) >= s.hold_days]
        if hold:
            reasons = Counter((t.hold or t.state) for t in hold).most_common(2)
            add(Finding("HOLD-STALE", "AMBER", "stuck", g, f"{pl(len(hold), 'ticket')} in {who(g)} on hold with no activity for {s.hold_days} days or more ("
                        + ", ".join(f"{r.lower()} {n}" for r, n in reasons) + f"): {nums(hold)}", lead(g), None,
                        "Chase once more with a closing date; close the ones waiting for a user who does not reply, saying how to reopen"), hold)
        nobody = [t for t in ts if not t.assignee and not t.on_hold and (now - t.opened).total_seconds() / 3600 >= s.unassigned_hours]
        if nobody:
            add(Finding("UNASSIGNED", "AMBER", "stuck", g, f"{pl(len(nobody), 'ticket')} in {who(g)} with nobody assigned for more than {s.unassigned_hours} hours: {nums(nobody)}",
                        lead(g), None, "Name who picks up the queue each day, and an alert when a ticket waits more than a day unassigned"), nobody)
    if d.sources.get("groups.csv"):
        orphan = sorted(g for g in by_group if not d.groups.get(g, Group(g)).owner)
        if orphan:
            add(Finding("NO-OWNER", "AMBER", "stuck", "Resolver groups", f"{pl(len(orphan), 'group')} with open tickets and no owner: "
                        + _list(f"{g} ({len(by_group[g])} open)" for g in orphan), own["itsm"], None,
                        "Name an owner for each queue, who answers for its age in the weekly review"))

    # --- handoffs and reopens
    bounce = [t for t in opn if t.reassign >= s.bounce]
    if len(bounce) >= s.bounce_min:
        pairs = Counter()
        bn = {t.number for t in bounce}
        for h in d.handoffs:
            if h["number"] in bn:
                pairs[tuple(sorted((h["from"], h["to"])))] += 1
        top = [f"{a} and {b} ({n} handoffs)" for (a, b), n in pairs.most_common(3)]
        add(Finding("PING-PONG", "AMBER", "handoffs", "Open tickets", f"{pl(len(bounce), 'open ticket')} reassigned {s.bounce} times or more"
                    + (f", most of them between {', and '.join(top)}" if top else f": {nums(bounce)}"),
                    own["itsm"], None, "Write down who keeps what for those pairs, with examples, and fix the categories that send tickets to the wrong group"), bounce)
    month = now - timedelta(days=30)
    for g in sorted({t.group for t in d.tickets}):
        rec = [t for t in d.tickets if t.group == g and ((t.resolved and t.resolved >= month) or (t.open and t.reopen and (t.updated or t.opened) >= month))]
        back = [t for t in rec if t.reopen]
        if len(rec) >= s.reopen_min and pct(len(back), len(rec)) >= s.reopen_pct:
            add(Finding("REOPENS", "AMBER", "handoffs", g, f"{pct(len(back), len(rec))} % of the resolutions in {who(g)} in the last 30 days came back "
                        f"({len(back)} of {len(rec)} reopened)", lead(g), None, "Resolve only after the user confirms (or after the agreed days with no reply), and check the top categories"))

    # --- repeat demand
    inc = Counter((t.category, t.service) for t in d.tickets if t.kind == "Incident" and t.opened >= month and t.category)
    before = Counter((t.category, t.service) for t in d.tickets if t.kind == "Incident" and month - timedelta(days=60) <= t.opened < month and t.category)
    for (cat, svc), n in sorted(inc.items(), key=lambda x: -x[1]):
        usual = before[(cat, svc)] / 2
        if n >= s.repeat_incidents and n >= s.spike_factor * max(usual, 1):
            add(Finding("REPEAT-INCIDENTS", "AMBER", "demand", f"{cat}" + (f" · {svc}" if svc else ""), f"{n} incidents in the last 30 days with the same category and service, "
                        f"against {usual:g} a month before: something changed, and one cause fixed once would remove most of them", own["problem"], None,
                        "Open a problem, publish the workaround as a known error and link the incidents to it"))
    req = Counter(t.category for t in d.tickets if t.kind == "Request" and t.opened >= now - timedelta(days=28) and t.category)
    for cat, n in sorted(req.items(), key=lambda x: -x[1]):
        if n >= s.repeat_requests:
            add(Finding("REPEAT-REQUESTS", "AMBER", "demand", cat, f"{n} requests in the last 4 weeks ({n / 4:.0f} a week), handled one by one",
                        own["itsm"], None, "Turn it into a form with automatic approval and fulfilment, or a self-service article"))

    # --- load by team
    loads = {g: len(ts) / d.groups[g].people for g, ts in by_group.items() if d.groups.get(g) and d.groups[g].people}
    mid = 0.0
    if len(loads) >= 3:
        mid = median(loads.values())
        for g, x in sorted(loads.items(), key=lambda kv: -kv[1]):
            if x >= s.load_factor * mid and len(by_group[g]) >= 20:
                add(Finding("LOAD-IMBALANCE", "AMBER", "load", g, f"{x:.1f} open tickets per person in {who(g)} ({len(by_group[g])} for {pl(d.groups[g].people, 'person', 'people')}), "
                            f"against a median of {mid:.1f} across the groups", own["desk"], None,
                            "Move work that does not need this group elsewhere (or to self-service), or agree temporary help, and check again in four weeks"))

    # --- tables, score and decisions
    for t in opn:
        rv.tickets.append({"number": t.number, "kind": t.kind, "priority": f"P{t.priority}", "state": t.state, "group": t.group, "assignee": t.assignee,
                           "category": t.category, "service": t.service, "opened": f"{t.opened:%Y-%m-%d}", "age_days": age_days(t, now),
                           "idle_days": idle_days(t, now), "past_target": "yes" if breached(t, now, s.sla_hours) else "", "reassign": t.reassign,
                           "reopen": t.reopen, "findings": " ".join(sorted(bad[t.number]))})
    rv.tickets.sort(key=lambda x: (not x["findings"], x["priority"], -x["age_days"]))
    bands = s.age_bands
    for g in sorted(by_group, key=lambda g: -len(by_group[g])):
        ts, x = by_group[g], d.groups.get(g, Group(g))
        rec = [t for t in d.tickets if t.group == g and t.resolved and t.resolved >= month]
        rv.groups.append({"group": g, "kind": x.kind, "owner": x.owner, "supplier": x.supplier, "people": x.people or "", "open": len(ts),
                          "per_person": round(len(ts) / x.people, 1) if x.people else "",
                          **{f"over_{b}d": sum(1 for t in ts if age_days(t, now) > b) for b in bands},
                          "past_target": sum(1 for t in ts if breached(t, now, s.sla_hours)), "on_hold": sum(1 for t in ts if t.on_hold),
                          "resolved_30d": len(rec), "median_age": int(median(age_days(t, now) for t in ts)) if ts else 0,
                          "findings": len([f for f in rv.findings if f.subject == g])})
    healthy = [t for t in opn if not bad[t.number]]
    rv.score = pct(len(healthy), len(opn)) if opn else 100.0

    def has(*codes, sev=None):
        return [f for f in rv.findings if f.code in codes and (sev is None or f.severity == sev)]

    def dec(t, detail, owner, due):
        rv.decisions.append({"decision": t, "detail": detail, "owner": owner, "due": workday(due)})
    soon = datetime.combine(today + timedelta(days=6), time(17, 0))
    if has("SLA-BREACHED", "OLD-TICKETS"):
        n_old = sum(1 for t in opn if "OLD-TICKETS" in bad[t.number])
        dec("Work the critical tickets past target and the oldest first", "; ".join(([f"{pl(len(crit), 'P1 or P2 ticket')} past target: " + _list((t.number for t in crit), 6)] if crit else [])
            + ([f"{pl(n_old, 'ticket')} older than {s.old_days} days in " + _list(f.subject for f in has('OLD-TICKETS'))] if n_old else [])),
            own["desk"], datetime.combine(today + timedelta(days=1), time(17, 0)))
    if has("HOLD-STALE", "NO-UPDATE", "UNASSIGNED"):
        n = {c: sum(1 for t in opn if c in bad[t.number]) for c in ("HOLD-STALE", "NO-UPDATE", "UNASSIGNED")}
        dec("Clean the queues: chase or close stale holds, update untouched tickets, assign the waiting ones",
            "; ".join(f"{pl(v, 'ticket')} {w}" for v, w in ((n["HOLD-STALE"], "on hold with no activity"), (n["NO-UPDATE"], "untouched"), (n["UNASSIGNED"], "unassigned")) if v),
            own["desk"], soon)
    if has("PING-PONG", "REOPENS"):
        dec("Fix the routing between the groups that bounce tickets, and close only with the user's confirmation",
            "; ".join([f.text.split(", most")[0] for f in has("PING-PONG")] + [f"{f.subject}: {f.text.split(' %')[0]} % reopened" for f in has("REOPENS")]),
            own["itsm"], soon + timedelta(days=7))
    if has("REPEAT-INCIDENTS", "REPEAT-REQUESTS"):
        dec("Open problems for the repeating incidents and automate the repeating requests",
            _list([f"{f.subject} ({f.text.split(' ')[0]} incidents)" for f in has("REPEAT-INCIDENTS")] + [f"{f.subject} ({f.text.split(' ')[0]} requests)" for f in has("REPEAT-REQUESTS")], 8),
            own["problem"], soon + timedelta(days=14))
    if has("BACKLOG-GROWING", "LOAD-IMBALANCE", "AGEING"):
        parts = [f"the backlog grew by {sum(x['net'] for x in last)} in {pl(s.growth_weeks, 'week')}" for _ in has("BACKLOG-GROWING")]
        if has("LOAD-IMBALANCE"):
            parts.append("open per person: " + ", ".join(f"{f.subject} {f.text.split(' ')[0]}" for f in has("LOAD-IMBALANCE")) + f" (median {mid:.1f})")
        if has("AGEING"):
            parts.append("older than 30 days: " + ", ".join(f"{f.subject} {f.text.split(' %')[0]} %" for f in has("AGEING")))
        dec("Match capacity to demand where the queues are growing or getting old", "; ".join(parts), own["desk"], soon + timedelta(days=14))
    if has("NO-OWNER"):
        dec("Give every queue an owner", has("NO-OWNER")[0].text, own["itsm"], soon)

    red = any(f.severity == "RED" for f in rv.findings)
    amber = any(f.severity == "AMBER" for f in rv.findings)
    rv.status = "RED" if red or rv.score < s.score_red else "AMBER" if amber or rv.score < s.score_amber else "GREEN"
    rv.findings.sort(key=lambda f: (SEV[f.severity], list(AREAS).index(f.area), f.code, f.subject))
    return rv


def summary(d: Data, rv: Review) -> dict:
    s, now = d.settings, d.settings.review
    opn = [t for t in d.tickets if t.open]
    weeks = rv.flow[-s.growth_weeks:]
    return {"status": rv.status, "score": rv.score, "previous": s.previous_score, "open": rv.open,
            "healthy": sum(1 for x in rv.tickets if not x["findings"]),
            "over_30": sum(1 for t in opn if age_days(t, now) > 30), "over_90": sum(1 for t in opn if age_days(t, now) > s.old_days),
            "past_target": sum(1 for t in opn if breached(t, now, s.sla_hours)), "on_hold": sum(1 for t in opn if t.on_hold),
            "inflow": sum(x["inflow"] for x in weeks), "outflow": sum(x["outflow"] for x in weeks), "groups": len(rv.groups),
            "red": sum(1 for f in rv.findings if f.severity == "RED"), "amber": sum(1 for f in rv.findings if f.severity == "AMBER"),
            "decisions": len(rv.decisions)}
