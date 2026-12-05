"""Outputs: report.html (score and tiles, decisions, every finding by area, the weekly flow, the groups and every open
ticket with a finding), backlog-pack.md (one page for the review) and the CSVs: open-tickets, groups, weekly-flow,
findings and actions."""
from __future__ import annotations

import csv
import html
from pathlib import Path

from .checks import AREAS, Review, pl, summary
from .model import FILES, Data

e = html.escape


def write_csv(path: Path, rows: list[dict], header: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: ("" if r.get(k) is None else r.get(k)) for k in header} for r in rows])


def _when(x) -> str:
    return "" if not x else f"{x:%a %d %b %Y}"


def write_findings(rv: Review, path: Path) -> None:
    write_csv(path, [{"severity": f.severity, "area": AREAS[f.area], "code": f.code, "subject": f.subject, "finding": f.text, "owner": f.owner,
                      "due": f.due.strftime("%Y-%m-%d") if f.due else "", "action": f.action} for f in rv.findings],
              ["severity", "area", "code", "subject", "finding", "owner", "due", "action"])


def write_actions(rv: Review, path: Path) -> None:
    write_csv(path, [{"ref": f"A{n:03d}", "severity": f.severity, "action": f.action, "subject": f.subject, "owner": f.owner,
                      "due": f.due.strftime("%Y-%m-%d") if f.due else "", "done": ""} for n, f in enumerate(rv.findings, 1)],
              ["ref", "severity", "action", "subject", "owner", "due", "done"])


def _trend(d: Data, rv: Review) -> str:
    p = d.settings.previous_score
    if p is None:
        return ""
    diff = round(rv.score - p, 1)
    return f"{'+' if diff >= 0 else ''}{diff} points on the last review ({p} %)"


def pack_md(d: Data, rv: Review, title: str) -> str:
    s, sm = d.settings, summary(d, rv)
    out = [f"# {title}", "", f"Review of {s.review:%a %d %b %Y} · {pl(sm['open'], 'open ticket')} · {pl(sm['groups'], 'resolver group')}", "",
           f"**Result: {rv.status}** · open tickets with no finding **{rv.score} %** ({sm['healthy']} of {sm['open']})"
           + (f" · {_trend(d, rv)}" if _trend(d, rv) else ""), "", "## Decisions", ""]
    out += [f"{n}. **{x['decision']}** — {x['detail']} · {x['owner']} · by {_when(x['due'])}" for n, x in enumerate(rv.decisions, 1)] or ["None this time."]
    out += ["", "## Red findings", ""]
    out += [f"- **{f.code}** · {f.subject}: {f.text} → {f.action} · {f.owner} · by {_when(f.due)}" for f in rv.findings if f.severity == "RED"] or ["None."]
    out += ["", "## Amber findings", ""]
    out += [f"- **{f.code}** · {f.subject}: {f.text.split(': ')[0]}" for f in rv.findings if f.severity == "AMBER"] or ["None."]
    out += ["", f"## Flow (last {s.flow_weeks} weeks)", "", "| Week of | In | Out | Net | Open at the end |", "|---|---:|---:|---:|---:|"]
    out += [f"| {x['week']} | {x['inflow']} | {x['outflow']} | {x['net']:+d} | {x['backlog']} |" for x in rv.flow]
    b = s.age_bands
    out += ["", "## Groups", "", f"| Group | Open | Per person | Over {b[1]} days | Over {s.old_days} days | Past target | On hold |", "|---|---:|---:|---:|---:|---:|---:|"]
    out += [f"| {g['group']}{' (' + g['supplier'] + ')' if g['supplier'] else ''} | {g['open']} | {g['per_person']} | {g[f'over_{b[1]}d']} | {g.get(f'over_{s.old_days}d', '')} | {g['past_target']} | {g['on_hold']} |" for g in rv.groups]
    out += ["", "## Headlines", "",
            f"- {sm['inflow']} tickets in and {sm['outflow']} out in the last {pl(s.growth_weeks, 'week')}.",
            f"- {sm['over_30']} open tickets older than 30 days, {sm['over_90']} older than {s.old_days}, {sm['past_target']} past their target, {sm['on_hold']} on hold.",
            f"- {sm['red']} red and {sm['amber']} amber findings, {pl(sm['decisions'], 'decision')}."]
    out += ["", "## Sources", ""] + [f"- {FILES[k]} ({k}): {v} rows" for k, v in d.sources.items()]
    out += ["", "## Notes", "", "- The score counts open tickets with no finding: not past target, not older than "
            f"{s.old_days} days, not untouched, not stale on hold, assigned, and not bouncing between groups.",
            "- Tickets on hold are not counted as past target, as most tools stop the clock. Every finding and action: findings.csv and actions.csv.", ""]
    return "\n".join(out)


CSS = """
:root{--bg:#f2eee6;--card:#fbf8f3;--ink:#0e1a24;--muted:#5d6670;--line:#e2dccf;--ok:#1e7a4c;--warn:#a46200;--bad:#b42318;--track:#e8e2d6}
@media (prefers-color-scheme:dark){:root{--bg:#0e1a24;--card:#142331;--ink:#f2eee6;--muted:#a9b3bb;--line:#24364a;--ok:#4cc38a;
--warn:#f0a83a;--bad:#f2685c;--track:#2b333b}}
*{box-sizing:border-box}body{border-top:4px solid #c4672b}h1{font-weight:800;letter-spacing:-.025em;text-transform:uppercase;line-height:1.05}h1::before{content:"IGG · IT Ops toolkit";display:block;font:600 11px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.14em;text-transform:uppercase;color:#c4672b;margin-bottom:10px}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:28px 18px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:34px 0 12px}
.muted{color:var(--muted)}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:20px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}.tile b{display:block;font-size:24px;white-space:nowrap}
.overall{display:inline-block;margin-top:14px;padding:6px 14px;border-radius:99px;font-weight:700;border:2px solid currentColor}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}tr:last-child td{border-bottom:0}.wrap{overflow-x:auto}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;white-space:nowrap;padding:1px 8px;border-radius:99px;font-size:12px;font-weight:600;border:1px solid currentColor}
.red{color:var(--bad)}.amber{color:var(--warn)}.green{color:var(--ok)}.grey{color:var(--muted)}td.fix{font-size:13px;color:var(--muted);min-width:200px;max-width:340px}
.bar{display:inline-block;width:90px;height:8px;border-radius:4px;background:var(--track);vertical-align:middle;margin-right:8px;overflow:hidden}
.code{white-space:nowrap;font-size:13px}.subj{min-width:120px;overflow-wrap:normal}.bar i{display:block;height:100%}.brk{overflow-wrap:anywhere;word-break:break-word}footer{margin-top:40px;font-size:13px}
"""
COLOUR = {"RED": "red", "AMBER": "amber", "GREEN": "green", "yes": "green", "no": "red"}


def _pill(x: str) -> str:
    return f"<span class='pill {COLOUR.get(x, 'grey')}'>{e(x)}</span>"


def _table(head: list[str], rows: list[str], empty: str = "Nothing to show.") -> str:
    if not rows:
        rows = [f"<tr><td colspan='{len(head)}'>{e(empty)}</td></tr>"]
    return "<div class='wrap'><table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join(rows) + "</table></div>"


def _bar(v: float, top: float, cls: str) -> str:
    w = 0 if not top else max(2, round(100 * v / top))
    return f"<span class='bar'><i class='{cls}' style='width:{w}%;background:currentColor'></i></span>"


def render_html(d: Data, rv: Review, title: str, max_rows: int = 80) -> str:
    s, sm = d.settings, summary(d, rv)
    b = s.age_bands
    h = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>",
         f"<h1>{e(title)}</h1><p class='muted'>Review of {s.review:%a %d %b %Y %H:%M} · " + ", ".join(f"{FILES[k]} ({v})" for k, v in d.sources.items()) + "</p>",
         f"<span class='overall {rv.status.lower()}'>{rv.status} · {rv.score} % of open tickets with no finding</span>"
         + (f" <span class='muted'>{e(_trend(d, rv))}</span>" if _trend(d, rv) else ""), "<div class='tiles'>"]
    tiles = [("Open", sm["open"]), ("No finding", sm["healthy"]), (f"Older than {b[1]} days", sm["over_30"]), (f"Older than {s.old_days} days", sm["over_90"]),
             ("Past target", sm["past_target"]), (f"In / out, {s.growth_weeks} weeks", f"{sm['inflow']} / {sm['outflow']}"), ("Red / amber", f"{sm['red']} / {sm['amber']}"),
             ("Decisions", sm["decisions"])]
    h += [f"<div class='tile'><span class='muted'>{e(k)}</span><b>{e(str(v))}</b></div>" for k, v in tiles] + ["</div>"]
    h.append("<h2>Decisions</h2>")
    h.append(_table(["Decision", "Detail", "Owner", "Due"], [f"<tr><td><b>{e(x['decision'])}</b></td><td class='brk'>{e(x['detail'])}</td>"
                    f"<td>{e(x['owner'])}</td><td class='num'>{e(_when(x['due']))}</td></tr>" for x in rv.decisions], "No decisions this time."))
    for area, label in AREAS.items():
        fs = [f for f in rv.findings if f.area == area]
        h.append(f"<h2>{e(label)} <span class='muted'>({len(fs)})</span></h2>")
        h.append(_table(["", "Code", "Subject", "Finding", "Action", "Owner", "Due"], [f"<tr><td>{_pill(f.severity)}</td><td class='code'>{e(f.code)}</td>"
                        f"<td class='subj'><b>{e(f.subject)}</b></td><td class='brk'>{e(f.text)}</td><td class='fix'>{e(f.action)}</td><td>{e(f.owner)}</td>"
                        f"<td class='num'>{e(_when(f.due))}</td></tr>" for f in fs], "Nothing to report."))
    top = max([x["inflow"] for x in rv.flow] + [x["outflow"] for x in rv.flow] + [1])
    h.append(f"<h2>Weekly flow <span class='muted'>(last {s.flow_weeks} weeks)</span></h2>")
    h.append(_table(["Week of", "In", "Out", "Net", "Open at the end"],
                    [f"<tr><td class='num'>{e(x['week'])}</td><td class='num'>{_bar(x['inflow'], top, 'amber')}{x['inflow']}</td>"
                     f"<td class='num'>{_bar(x['outflow'], top, 'green')}{x['outflow']}</td><td class='num {'red' if x['net'] > 0 else 'green'}'>{x['net']:+d}</td>"
                     f"<td class='num'>{x['backlog']}</td></tr>" for x in rv.flow]))
    h.append("<h2>Resolver groups</h2>")
    h.append(_table(["Group", "Kind", "Owner", "Open", "Per person", f"Over {b[1]} days", f"Over {s.old_days} days", "Past target", "On hold", "Median age"],
                    [f"<tr><td><b>{e(g['group'])}</b>{'<br><span class=muted>' + e(g['supplier']) + '</span>' if g['supplier'] else ''}</td><td>{e(g['kind'])}</td>"
                     f"<td>{e(g['owner'] or '—')}</td><td class='num'>{g['open']}</td><td class='num'>{g['per_person']}</td><td class='num'>{g[f'over_{b[1]}d']}</td>"
                     f"<td class='num'>{g.get(f'over_{s.old_days}d', '')}</td><td class='num'>{g['past_target']}</td><td class='num'>{g['on_hold']}</td>"
                     f"<td class='num'>{g['median_age']} d</td></tr>" for g in rv.groups]))
    flagged = [x for x in rv.tickets if x["findings"]]
    h.append(f"<h2>Open tickets with a finding <span class='muted'>({len(flagged)}{', the first ' + str(max_rows) + ' shown' if len(flagged) > max_rows else ''})</span></h2>")
    h.append(_table(["Ticket", "Priority", "Group", "State", "Age", "Idle", "Findings"],
                    [f"<tr><td><b>{e(x['number'])}</b><br><span class='muted'>{e(x['category'])}{' · ' + e(x['service']) if x['service'] else ''}</span></td>"
                     f"<td>{e(x['priority'])}</td><td>{e(x['group'])}<br><span class='muted'>{e(x['assignee'] or 'unassigned')}</span></td><td>{e(x['state'])}</td>"
                     f"<td class='num'>{x['age_days']} d</td><td class='num'>{x['idle_days']} d</td><td class='brk'>{e(x['findings'])}</td></tr>"
                     for x in flagged[:max_rows]], "Every open ticket is clean."))
    h.append(f"<p class='muted'>Every open ticket, with its age and findings, is in open-tickets.csv ({pl(sm['healthy'], 'ticket')} with no finding).</p>")
    h.append("<footer class='muted'>Tickets on hold are not counted as past target. The targets and limits are this organisation's own (settings.json).</footer></main></body></html>")
    return "\n".join(h)
