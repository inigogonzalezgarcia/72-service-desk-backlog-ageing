import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from sdbacklog import simulate
from sdbacklog.checks import review, summary
from sdbacklog.cli import OUTPUTS, run
from sdbacklog.model import is_open, kind, load, parse_dt, priority

NOW = datetime(2026, 12, 4, 17, 0)
TH = ["Number", "Type", "Priority", "State", "On hold reason", "Assignment group", "Assigned to", "Category", "Service", "Opened", "Updated", "Resolved",
      "Reassignment count", "Reopen count", "Location"]
N = iter(range(1, 100000))


def t(days_ago):
    return "" if days_ago is None else (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def tk(group="Desk", opened=1, state="In Progress", prio="P3", updated=0.2, resolved=None, typ="Incident", who="Ana", hold="", cat="Laptop", svc="Workstations",
       reassign=0, reopen=0):
    if resolved is not None:
        state = "Closed"
    return [f"INC{next(N):06d}", typ, prio, state, hold, group, who, cat, svc, t(opened), t(updated if resolved is None else resolved), t(resolved), reassign, reopen, "HQ"]


def write(folder: Path, tickets, groups=None, handoffs=None, settings=None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, header, rows in (("tickets.csv", TH, tickets), ("groups.csv", ["Group", "Owner", "Kind", "People", "Supplier"], groups),
                               ("handoffs.csv", ["Number", "From", "To", "At"], handoffs)):
        if rows is None:
            continue
        with (folder / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
    (folder / "settings.json").write_text(json.dumps({"organisation": "Test", "review": NOW.strftime("%Y-%m-%d %H:%M:%S"), **(settings or {})}), encoding="utf-8")
    return folder


def codes(rv):
    return [f.code for f in rv.findings]


def steady(group="Desk", weeks=6, n=3):
    """Tickets opened and resolved within each past week, so the flow is balanced."""
    return [tk(group, opened=7 * w + 3, resolved=7 * w + 2) for w in range(1, weeks + 1) for _ in range(n)]


def test_model_helpers():
    assert priority("1 - Critical") == 1 and priority("P2") == 2 and priority("High") == 2 and priority("Medium") == 3 and priority("") == 4
    assert kind("Service Request") == "Request" and kind("sc_req_item") == "Request" and kind("Incident") == "Incident"
    assert is_open("Awaiting user") and is_open("In Progress") and not is_open("Resolved") and not is_open("Cancelled")
    assert parse_dt("2026-12-01T09:30:00.000+0100").hour == 9 and parse_dt("01/12/2026 09:30").day == 1 and parse_dt("soon") is None


def test_healthy_desk_has_no_findings(tmp_path):
    rv = review(load(write(tmp_path, steady() + [tk(opened=1), tk(opened=0.5, prio="P2", updated=0.1)])))
    assert rv.findings == [] and rv.status == "GREEN" and rv.score == 100.0 and rv.decisions == []


def test_growing_backlog(tmp_path):
    rows = steady(weeks=8) + [tk(opened=7 * w + 2, updated=1) for w in range(4) for _ in range(3)]
    rv = review(load(write(tmp_path / "a", rows)))
    f = next(f for f in rv.findings if f.code == "BACKLOG-GROWING")
    assert f.severity == "RED" and "12 more open" in f.text and rv.flow[-1]["net"] > 0
    rows2 = rows + [tk(opened=40) for _ in range(150)]           # a big, older backlog: four weeks of growth are a small share of it
    rv2 = review(load(write(tmp_path / "b", rows2)))
    assert next(f for f in rv2.findings if f.code == "BACKLOG-GROWING").severity == "AMBER"


def test_critical_past_target_and_hold_stops_the_clock(tmp_path):
    rv = review(load(write(tmp_path, [tk(prio="P1", opened=0.5, who=""), tk(prio="P2", opened=2), tk(prio="P2", opened=3, state="On Hold", hold="Awaiting user", updated=1),
                                      tk(prio="P3", opened=6)])))
    sla = [f for f in rv.findings if f.code == "SLA-BREACHED"]
    assert len(sla) == 2 and all(f.severity == "RED" for f in sla) and "nobody is assigned" in sla[0].text
    assert sum(1 for x in rv.tickets if x["past_target"]) == 3        # the P3 is past its 5 days too, but is not a critical finding
    assert rv.decisions[0]["decision"].startswith("Work the critical tickets")


def test_ageing_and_old_tickets(tmp_path):
    rows = [tk("ERP", opened=45) for _ in range(9)] + [tk("ERP", opened=2) for _ in range(9)] + [tk("ERP", opened=120), tk("ERP", opened=200)]
    rv = review(load(write(tmp_path, rows)))
    age = next(f for f in rv.findings if f.code == "AGEING")
    assert age.severity == "RED" and "55.0 %" in age.text and "11 of 20" in age.text
    old = next(f for f in rv.findings if f.code == "OLD-TICKETS")
    assert old.subject == "ERP" and old.text.startswith("2 tickets")
    rv2 = review(load(write(tmp_path / "b", rows[:12])))              # under 20 open: the share is not judged
    assert "AGEING" not in codes(rv2)


def test_untouched_stale_holds_and_unassigned(tmp_path):
    rows = [tk(opened=20, updated=9), tk(opened=20, updated=12, state="On Hold", hold="Awaiting user"), tk(opened=20, updated=5, state="On Hold", hold="Awaiting user"),
            tk(opened=2, who="", state="New"), tk(opened=0.5, who="", state="New")]
    rv = review(load(write(tmp_path, rows)))
    assert sorted(c for c in codes(rv) if c in ("NO-UPDATE", "HOLD-STALE", "UNASSIGNED")) == ["HOLD-STALE", "NO-UPDATE", "UNASSIGNED"]
    assert "awaiting user 1" in next(f for f in rv.findings if f.code == "HOLD-STALE").text
    assert next(f for f in rv.findings if f.code == "UNASSIGNED").text.startswith("1 ticket")


def test_groups_owner_kind_and_supplier(tmp_path):
    groups = [["Desk", "Laura", "internal", 4, ""], ["POS", "", "Vendor", 2, "POS Co"]]
    rv = review(load(write(tmp_path, [tk("Desk"), tk("POS", opened=20, updated=15)], groups)))
    assert next(f for f in rv.findings if f.code == "NO-OWNER").text.endswith("POS (1 open)")
    f = next(f for f in rv.findings if f.code == "NO-UPDATE")
    assert "POS (POS Co)" in f.text and "supplier" in f.action and f.owner == "Service desk lead"
    assert rv.groups[0]["kind"] in ("internal", "vendor")


def test_ping_pong_with_handoffs(tmp_path):
    rows = [tk("EUC" if i % 2 else "POS", opened=10, reassign=4) for i in range(10)] + [tk(opened=1, reassign=1)]
    hand = [[r[0], a, b, t(5)] for r in rows[:10] for a, b in (("EUC", "POS"), ("POS", "EUC"))]
    rv = review(load(write(tmp_path, rows, handoffs=hand)))
    f = next(f for f in rv.findings if f.code == "PING-PONG")
    assert f.text.startswith("10 open tickets") and "EUC and POS (20 handoffs)" in f.text
    assert sum(1 for x in rv.tickets if "PING-PONG" in x["findings"]) == 10
    rv2 = review(load(write(tmp_path / "b", rows[:9])))
    assert "PING-PONG" not in codes(rv2)


def test_reopens(tmp_path):
    rows = [tk("Near", opened=10, resolved=9, reopen=1 if i < 4 else 0) for i in range(25)] + [tk("Desk", opened=10, resolved=9) for _ in range(25)]
    rv = review(load(write(tmp_path, rows)))
    f = [f for f in rv.findings if f.code == "REOPENS"]
    assert len(f) == 1 and f[0].subject == "Near" and "16.0 %" in f[0].text


def test_repeat_incidents_spike_and_requests(tmp_path):
    rows = [tk(opened=5, resolved=4, cat="VPN", svc="Remote access") for _ in range(18)]
    rows += [tk(opened=50, resolved=49, cat="VPN", svc="Remote access") for _ in range(8)]
    rows += [tk(opened=5, resolved=4, cat="Outlook", svc="M365") for _ in range(20)] + [tk(opened=50, resolved=49, cat="Outlook", svc="M365") for _ in range(40)]
    rows += [tk(opened=3, resolved=2, typ="Service Request", cat="Password reset") for _ in range(45)]
    rv = review(load(write(tmp_path, rows)))
    rep = [f for f in rv.findings if f.code == "REPEAT-INCIDENTS"]
    assert [f.subject for f in rep] == ["VPN · Remote access"] and "against 4 a month before" in rep[0].text   # Outlook is busy but steady
    assert [f.subject for f in rv.findings if f.code == "REPEAT-REQUESTS"] == ["Password reset"]


def test_load_imbalance(tmp_path):
    groups = [["A", "x", "internal", 2, ""], ["B", "x", "internal", 4, ""], ["C", "x", "internal", 4, ""], ["D", "x", "internal", 4, ""]]
    rows = [tk("A") for _ in range(24)] + [tk(g) for g in "BCD" for _ in range(12)]
    rv = review(load(write(tmp_path, rows, groups)))
    f = [f for f in rv.findings if f.code == "LOAD-IMBALANCE"]
    assert len(f) == 1 and f[0].subject == "A" and f[0].text.startswith("12.0 open tickets per person")


def test_score_status_and_other_column_names(tmp_path):
    rows = [tk(opened=1) for _ in range(9)] + [tk(opened=20, updated=10)]
    d = load(write(tmp_path / "a", rows))
    rv = review(d)
    assert rv.score == 90.0 and rv.status == "AMBER" and [x["decision"] for x in rv.decisions][0].startswith("Clean the queues")
    assert summary(d, rv)["open"] == 10 and summary(d, rv)["healthy"] == 9
    f = tmp_path / "b"
    f.mkdir()
    (f / "tickets.csv").write_text("Key;Issue Type;Priority;Status;Team;Assignee;Created;Updated\nSD-1;Service Request;High;Waiting for support;Desk;Ana;2026-12-01T09:00:00.000+0100;2026-12-03T10:00:00.000+0100\n",
                                  encoding="utf-8")
    d2 = load(f)
    x = d2.tickets[0]
    assert x.number == "SD-1" and x.kind == "Request" and x.priority == 2 and x.open and x.group == "Desk" and d2.sources == {"tickets.csv": 1}
    with pytest.raises(FileNotFoundError):
        load(tmp_path / "nothing")


def test_demo_end_to_end(tmp_path):
    simulate.write(tmp_path / "data")
    sm = run(tmp_path / "data", tmp_path / "out")
    for name in OUTPUTS:
        assert (tmp_path / "out" / name).stat().st_size > 0
    assert sm["status"] == "RED" and sm["open"] == 218 and sm["healthy"] == 64 and sm["red"] == 4 and sm["decisions"] == 6
    got = (tmp_path / "out" / "findings.csv").read_text(encoding="utf-8")
    for code in ("BACKLOG-GROWING", "SLA-BREACHED", "AGEING", "OLD-TICKETS", "HOLD-STALE", "NO-UPDATE", "UNASSIGNED", "NO-OWNER", "PING-PONG", "REOPENS",
                 "REPEAT-INCIDENTS", "REPEAT-REQUESTS", "LOAD-IMBALANCE"):
        assert code in got
    assert "Decisions" in (tmp_path / "out" / "backlog-pack.md").read_text(encoding="utf-8")


def test_demo_is_deterministic(tmp_path):
    def digest(folder):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(simulate.write(folder).iterdir())}
    assert digest(tmp_path / "a") == digest(tmp_path / "b")
