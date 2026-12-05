"""Command line: `demo` writes the fictional Adventure Works data to sample_data/ and builds the outputs;
`review` runs on your own files."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import report, simulate
from .checks import pl, review, summary
from .model import load

OUTPUTS = ("report.html", "backlog-pack.md", "open-tickets.csv", "groups.csv", "weekly-flow.csv", "findings.csv", "actions.csv")


def run(data: Path, out: Path, title: str | None = None) -> dict:
    d = load(data)
    rv = review(d)
    title = title or f"{d.settings.organisation} · service desk backlog review"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(report.render_html(d, rv, title), encoding="utf-8")
    (out / "backlog-pack.md").write_text(report.pack_md(d, rv, title), encoding="utf-8")
    report.write_csv(out / "open-tickets.csv", rv.tickets, ["number", "kind", "priority", "state", "group", "assignee", "category", "service", "opened",
                                                            "age_days", "idle_days", "past_target", "reassign", "reopen", "findings"])
    bands = [f"over_{b}d" for b in d.settings.age_bands]
    report.write_csv(out / "groups.csv", rv.groups, ["group", "kind", "supplier", "owner", "people", "open", "per_person", *bands, "past_target", "on_hold",
                                                     "median_age", "resolved_30d", "findings"])
    report.write_csv(out / "weekly-flow.csv", rv.flow, ["week", "inflow", "outflow", "net", "backlog"])
    report.write_findings(rv, out / "findings.csv")
    report.write_actions(rv, out / "actions.csv")
    return summary(d, rv)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sdbacklog", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    dm = sub.add_parser("demo", help="write the fictional data to sample_data/ and build the outputs")
    dm.add_argument("--data", type=Path, default=Path("sample_data"))
    dm.add_argument("--out", type=Path, default=Path("output"))
    rv = sub.add_parser("review", help="build the outputs from your own files")
    rv.add_argument("data", type=Path, help="folder with tickets.csv, and optionally groups.csv, handoffs.csv and settings.json")
    rv.add_argument("--out", type=Path, default=Path("output"))
    rv.add_argument("--title", help="title of the report and the pack")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            simulate.write(a.data)
            sm = run(a.data, a.out)
        else:
            sm = run(a.data, a.out, a.title)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{sm['status']}: {sm['score']} % of open tickets with no finding ({sm['healthy']} of {sm['open']}), {sm['over_30']} older than 30 days, "
          f"{sm['past_target']} past target, {sm['inflow']} in and {sm['outflow']} out in 4 weeks, {sm['red']} red and {sm['amber']} amber findings, "
          f"{pl(sm['decisions'], 'decision')}")
    print(f"outputs in {a.out}/: {', '.join(OUTPUTS)}")
    return 0
