"""The fictional demo: Adventure Works, a bicycle maker with its head office in Valencia, a factory in Vitoria and 24
shops, reviewing its service desk backlog on Friday 4 December 2026: 16 weeks of tickets from its tool, eight resolver
groups (one first-line team run by a nearshore partner and one by the point-of-sale supplier) and the reassignments
between them. Every company, person, ticket and figure is made up; the problems are placed on purpose. The output is
deterministic: the same files every run."""
from __future__ import annotations

import csv
import json
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

REVIEW = datetime(2026, 12, 4, 17, 0)
START = REVIEW - timedelta(weeks=16)

SETTINGS = {
    "organisation": "Adventure Works",
    "review": REVIEW.strftime("%Y-%m-%d %H:%M:%S"),
    "sla_hours": {"1": 4, "2": 24, "3": 120, "4": 240},
    "age_bands": [7, 30, 90],
    "flow_weeks": 12,
    "growth_weeks": 4,
    "growth_red_pct": 10.0,
    "ageing_amber_pct": 25.0,
    "ageing_red_pct": 40.0,
    "old_days": 90,
    "no_update_days": 7,
    "hold_days": 10,
    "unassigned_hours": 24,
    "bounce": 3,
    "bounce_min": 10,
    "reopen_pct": 8.0,
    "reopen_min": 20,
    "repeat_incidents": 15,
    "spike_factor": 2.0,
    "repeat_requests": 40,
    "load_factor": 1.6,
    "score_amber": 85.0,
    "score_red": 70.0,
    "previous_score": 41.0,
    "owners": {"desk": "Service desk lead", "itsm": "ITSM process owner", "problem": "Problem manager"},
}

# group, owner, kind, people, supplier, share of the inflow, median days to resolve, spread
GROUPS = [
    ("Service Desk L1", "Laura Prado", "internal", 6, "", 0.27, 0.4, 1.1),
    ("Service Desk L1 Nearshore", "Marco Teixeira", "offshore", 8, "Nearshore partner", 0.30, 0.5, 1.2),
    ("End User Computing", "Diego López", "internal", 3, "", 0.15, 2.5, 1.2),
    ("Network", "Sergio Núñez", "internal", 3, "", 0.06, 1.5, 1.1),
    ("ERP Applications", "Elena Ruiz", "internal", 4, "", 0.09, 5.0, 1.3),
    ("Retail POS", "Andrés Gil", "vendor", 3, "POS supplier", 0.07, 3.0, 1.2),
    ("Identity and Access", "Nuria Campos", "internal", 2, "", 0.04, 0.8, 1.0),
    ("Factory IT", "", "internal", 2, "", 0.02, 4.0, 1.2),
]
# per group: kind, category, service, weight
CATS = {
    "Service Desk L1": [("Request", "Password reset", "Accounts", 22), ("Incident", "Outlook and mail", "Microsoft 365", 14), ("Request", "Shared folder access", "File services", 19),
                        ("Incident", "Teams calls", "Microsoft 365", 8), ("Request", "Software install", "Workstations", 7), ("Incident", "VPN", "Remote access", 3),
                        ("Incident", "Printing", "Printing", 7), ("Request", "Mobile phone", "Mobile", 4)],
    "End User Computing": [("Incident", "Laptop hardware", "Workstations", 30), ("Request", "New laptop", "Workstations", 18), ("Incident", "Printing", "Printing", 14),
                           ("Incident", "Windows update", "Workstations", 10), ("Request", "Monitor or dock", "Workstations", 10)],
    "Network": [("Incident", "Wi-Fi", "Network", 30), ("Incident", "Shop connection", "Network", 22), ("Request", "Firewall change", "Network", 14), ("Incident", "VPN", "Remote access", 4)],
    "ERP Applications": [("Incident", "ERP error", "ERP", 34), ("Request", "ERP report", "ERP", 20), ("Request", "ERP role", "ERP", 20), ("Incident", "Interface failure", "ERP", 8)],
    "Retail POS": [("Incident", "Card terminal", "Shop POS", 14), ("Incident", "Receipt printer", "Shop POS", 18), ("Incident", "Till freezes", "Shop POS", 20),
                   ("Request", "Price update", "Shop POS", 10)],
    "Identity and Access": [("Request", "Access request", "Entra ID", 30), ("Incident", "MFA", "Entra ID", 16), ("Request", "Guest account", "Entra ID", 6)],
    "Factory IT": [("Incident", "Label printer", "Factory", 14), ("Incident", "Handheld scanner", "Factory", 12), ("Request", "Shop-floor PC", "Factory", 6)],
}
CATS["Service Desk L1 Nearshore"] = CATS["Service Desk L1"]
FIRST = ["Ana", "Luis", "Marta", "Pablo", "Irene", "Jorge", "Clara", "Raúl", "Sofía", "Iván", "Lucía", "Hugo", "Paula", "Óscar", "Elena", "Adrián", "Rosa", "Tomás",
         "Noelia", "Víctor", "Inés", "Rubén", "Carmen", "Álvaro", "Silvia"]
LAST = ["Martín", "Gómez", "Sanz", "Ortega", "Vidal", "Molina", "Romero", "Castro", "Navarro", "Iglesias", "Herrera", "Pastor", "Cano", "Lozano", "Rey"]
PRIO = [(1, 1), (2, 5), (3, 62), (4, 32)]
# share of P3 and P4 tickets that stall for weeks (more in the last six weeks, when demand went up)
STALL = {"Service Desk L1": 0.02, "Service Desk L1 Nearshore": 0.09, "End User Computing": 0.12, "Network": 0.05, "ERP Applications": 0.22,
         "Retail POS": 0.16, "Identity and Access": 0.03, "Factory IT": 0.18}


def _t(x: datetime | None) -> str:
    return "" if x is None else x.strftime("%Y-%m-%d %H:%M:%S")


def _csv(path: Path, header: list[str], rows: list[list]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def _pick(rnd: random.Random, items, weight=lambda x: x[-1]):
    return rnd.choices(items, weights=[weight(x) for x in items])[0]


def build() -> tuple[list[dict], list[list], list[list]]:
    rnd = random.Random(72)
    staff = {g[0]: [f"{rnd.choice(FIRST)} {rnd.choice(LAST)}" for _ in range(g[3])] for g in GROUPS}
    tickets = []

    def new(group, kind, cat, svc, opened, prio=None):
        t = {"group": group, "kind": kind, "cat": cat, "svc": svc, "opened": opened, "prio": prio or _pick(rnd, PRIO)[0], "assignee": rnd.choice(staff[group]),
             "state": "Closed", "hold": "", "updated": None, "resolved": None, "reassign": rnd.choices([0, 1, 2], [70, 24, 6])[0], "reopen": 0,
             "site": rnd.choice(["Valencia HQ", "Valencia HQ", "Vitoria factory"] + [f"Shop {n:02d}" for n in range(1, 25)][:6])}
        tickets.append(t)
        return t

    # 16 weeks of demand: about 105 a week, 20 % more in the last six
    day = START
    while day < REVIEW:
        wd = day.weekday()
        rate = (22 if wd < 5 else 3) * (1.2 if day >= REVIEW - timedelta(weeks=6) else 1.0)
        for _ in range(int(rate) + (1 if rnd.random() < rate % 1 else 0)):
            opened = day + timedelta(hours=rnd.uniform(7.5, 19))
            if opened >= REVIEW:
                continue
            g = _pick(rnd, GROUPS, lambda x: x[5])
            kind, cat, svc, _w = _pick(rnd, CATS[g[0]])
            t = new(g[0], kind, cat, svc, opened)
            med = g[6] * (0.3 if t["prio"] <= 2 else 1.0) * (1.5 if g[0] in ("End User Computing", "ERP Applications") and opened >= REVIEW - timedelta(weeks=6) else 1.0)
            delay = rnd.lognormvariate(math.log(med), g[7])
            recent = opened >= REVIEW - timedelta(weeks=6)
            if t["prio"] > 2 and rnd.random() < STALL[g[0]] * (1.7 if recent else 1.0):
                delay = rnd.uniform(12, 110)          # parked: waiting for someone, or just forgotten
            t["resolved"] = opened + timedelta(days=delay) if opened + timedelta(days=delay) < REVIEW else None
        day += timedelta(days=1)

    # a VPN certificate that expired early in November, and card terminals after a supplier update: the spikes
    for i in range(23):
        new(rnd.choice(["Service Desk L1", "Service Desk L1 Nearshore"]), "Incident", "VPN", "Remote access", REVIEW - timedelta(days=rnd.uniform(1, 29)), 3)
    for i in range(20):
        new("Retail POS", "Incident", "Card terminal", "Shop POS", REVIEW - timedelta(days=rnd.uniform(1, 26)), 3)
    for t in tickets[-43:]:
        d = rnd.lognormvariate(math.log(0.6), 0.8)
        t["resolved"] = t["opened"] + timedelta(days=d) if t["opened"] + timedelta(days=d) < REVIEW else None
    # tickets older than three months that never closed
    for g, n in (("ERP Applications", 11), ("Factory IT", 5), ("Retail POS", 4), ("End User Computing", 2)):
        for _ in range(n):
            kind, cat, svc, _w = _pick(rnd, CATS[g])
            new(g, kind, cat, svc, REVIEW - timedelta(days=rnd.uniform(95, 230)), rnd.choice([3, 3, 4]))
    # two P2 incidents past their 24-hour target
    p2 = [new("Network", "Incident", "Shop connection", "Network", REVIEW - timedelta(days=3, hours=4), 2),
          new("ERP Applications", "Incident", "Interface failure", "ERP", REVIEW - timedelta(days=2, hours=1), 2)]
    p2[1]["assignee"] = ""

    tickets.sort(key=lambda t: t["opened"])
    inc = req = 0
    for t in tickets:
        if t["kind"] == "Incident":
            inc += 1
            t["number"] = f"INC{41000 + inc:07d}"
        else:
            req += 1
            t["number"] = f"REQ{19000 + req:07d}"

    # critical tickets close in time unless placed; the open ones get their state and last update
    for t in tickets:
        if t["prio"] <= 2 and t not in p2 and t["resolved"] is None and REVIEW - t["opened"] > timedelta(hours=4 if t["prio"] == 1 else 20):
            t["resolved"] = t["opened"] + timedelta(hours=rnd.uniform(1, 3 if t["prio"] == 1 else 18))
        if t["resolved"] is not None:
            t["updated"] = t["resolved"]
            t["state"] = "Closed" if REVIEW - t["resolved"] > timedelta(days=3) else "Resolved"
            continue
        age = (REVIEW - t["opened"]).total_seconds() / 86400
        t["state"] = "In Progress" if age > 0.3 else "New"
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(0.05, min(age, 3.5)))
    opn = [t for t in tickets if t["resolved"] is None]
    by = {}
    for t in opn:
        by.setdefault(t["group"], []).append(t)

    def some(g, n, cond=lambda t: True, oldest=False):
        xs = [t for t in by.get(g, []) if cond(t) and t not in p2]
        if oldest:
            xs.sort(key=lambda t: t["opened"])
            return xs[:n]
        return rnd.sample(xs, min(n, len(xs)))

    # nearshore first line: waiting for users who never answer, and resolutions that come back
    for t in some("Service Desk L1 Nearshore", 31, lambda t: (REVIEW - t["opened"]).days >= 12, oldest=True):
        t["state"], t["hold"] = "On Hold", "Awaiting user"
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(11, min(40, (REVIEW - t["opened"]).days)))
    for t in some("Service Desk L1", 6, lambda t: (REVIEW - t["opened"]).days >= 3):
        t["state"], t["hold"] = "On Hold", "Awaiting user"
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(1, 3))
    # end user computing: work nobody has touched for a week or more
    for t in some("End User Computing", 18, lambda t: (REVIEW - t["opened"]).days >= 9):
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(8, min(26, (REVIEW - t["opened"]).days)))
    # the point-of-sale supplier: waiting on itself, and silent
    for t in some("Retail POS", 9, lambda t: (REVIEW - t["opened"]).days >= 15):
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(14, min(35, (REVIEW - t["opened"]).days)))
    for t in some("Retail POS", 5, lambda t: (REVIEW - t["opened"]).days >= 3 and (REVIEW - t["updated"]).days < 5):
        t["state"], t["hold"] = "On Hold", "Awaiting supplier"
    # factory IT: a queue nobody owns, with tickets nobody picked up
    for t in some("Factory IT", 12, lambda t: (REVIEW - t["opened"]).days >= 2):
        t["assignee"], t["state"] = "", "New"
    # ERP: the oldest are on hold with the supplier of a module
    for t in some("ERP Applications", 4, lambda t: (REVIEW - t["opened"]).days > 90):
        t["state"], t["hold"] = "On Hold", "Awaiting supplier"
        t["updated"] = REVIEW - timedelta(days=rnd.uniform(2, 6))
    # bouncing: receipt printers between desktop support and the POS supplier, Wi-Fi in the shops between the desk and network
    handoffs = []
    pairs = [("End User Computing", "Retail POS", 16, lambda t: t["cat"] in ("Receipt printer", "Printing", "Till freezes")),
             ("Service Desk L1 Nearshore", "Network", 9, lambda t: t["cat"] in ("Wi-Fi", "Shop connection", "VPN")),
             ("Service Desk L1", "End User Computing", 4, lambda t: True)]
    for a, b, n, cond in pairs:
        cand = [t for t in opn if t["group"] in (a, b) and cond(t) and t not in p2 and t["reassign"] < 3 and (REVIEW - t["opened"]).days >= 4]
        for t in rnd.sample(cand, min(n, len(cand))):
            hops = rnd.choice([3, 3, 4, 5])
            t["reassign"] = hops
            seq = [t["group"] if hops % 2 == 0 else (b if t["group"] == a else a)]
            for _ in range(hops):
                seq.append(b if seq[-1] == a else a)
            t["group"] = seq[-1]
            span = (REVIEW - t["opened"]).total_seconds() / 86400
            for k in range(hops):
                handoffs.append([t["number"], seq[k], seq[k + 1], _t(t["opened"] + timedelta(days=span * (k + 1) / (hops + 1)))])
    for t in tickets:
        if t["reassign"] in (1, 2) and t["resolved"] is not None and rnd.random() < 0.25:
            g = t["group"]
            other = "Service Desk L1" if g != "Service Desk L1" else "End User Computing"
            for k in range(t["reassign"]):
                handoffs.append([t["number"], other if k % 2 == 0 else g, g if k % 2 == 0 else other, _t(t["opened"] + timedelta(hours=2 + k))])
    # reopens: the nearshore desk resolves before the user confirms
    month = REVIEW - timedelta(days=30)
    for t in tickets:
        if t["resolved"] is not None and t["resolved"] >= month:
            if rnd.random() < (0.15 if t["group"] == "Service Desk L1 Nearshore" else 0.03):
                t["reopen"] = 1
    handoffs.sort(key=lambda h: h[3])
    groups = [[g[0], g[1], g[2], g[3], g[4]] for g in GROUPS]
    return tickets, groups, handoffs


def write(folder: Path) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tickets, groups, handoffs = build()
    rows = [[t["number"], t["kind"], f"P{t['prio']}", t["state"], t["hold"], t["group"], t["assignee"], t["cat"], t["svc"], _t(t["opened"]),
             _t(t["updated"]), _t(t["resolved"]), t["reassign"], t["reopen"], t["site"]] for t in tickets]
    _csv(folder / "tickets.csv", ["Number", "Type", "Priority", "State", "On hold reason", "Assignment group", "Assigned to", "Category", "Service", "Opened",
                                  "Updated", "Resolved", "Reassignment count", "Reopen count", "Location"], rows)
    _csv(folder / "groups.csv", ["Group", "Owner", "Kind", "People", "Supplier"], groups)
    _csv(folder / "handoffs.csv", ["Number", "From", "To", "At"], handoffs)
    (folder / "settings.json").write_text(json.dumps(SETTINGS, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return folder
