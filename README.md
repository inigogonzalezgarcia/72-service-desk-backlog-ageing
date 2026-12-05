# Service Desk Backlog & Ageing

The question for the weekly service review: is the backlog growing, where are tickets getting old, and why? It reads
an export of the tickets from the service desk tool, the resolver groups and the reassignments between them, and
puts together:

- **Flow:** tickets in and out week by week for 12 weeks, and whether more came in than went out several weeks running.
- **Age and SLA:** P1 and P2 tickets past their resolution target, groups whose queue is getting old, and tickets older than three months.
- **Stuck tickets:** tickets nobody has touched for a week, tickets on hold waiting for users who never answer, tickets nobody picked up, and queues with no owner.
- **Handoffs and reopens:** tickets passed back and forth between two groups, and groups whose resolutions come back.
- **Repeat demand:** incidents that spiked against their usual month (a problem to open), and requests handled one by one dozens of times (something to automate).
- **Load by team:** open tickets per person, against the other groups.

Internal teams, offshore teams and suppliers are read the same way: a supplier's group is named with the supplier,
and its actions go to the weekly review with them. Every finding has an owner and a due date, the share of open tickets
with no finding is the **score**, the choices (work the oldest and the critical ones first, clean the queues, fix
the routing, open problems and automate, match capacity to demand, give every queue an owner) become **decisions**,
and `backlog-pack.md` is the page for the review.

Python 3.10+, standard library only. It runs with fictional demo data out of the box. Read-only exporters for
ServiceNow and Jira Service Management; any tool that exports a CSV works with the column names it already uses.

It sits next to [04-itsm-kpi-dashboard](https://github.com/inigogonzalezgarcia/04-itsm-kpi-dashboard), for SLA by
priority, [28-euc-provider-service-review](https://github.com/inigogonzalezgarcia/28-euc-provider-service-review),
for the monthly review with a support provider, and [46-problem-management-review](https://github.com/inigogonzalezgarcia/46-problem-management-review),
for the problems that repeat demand points to.

![Report generated from the demo data](docs/report.webp)

## Why

A backlog rarely grows because people do not work. It grows because:

- forty tickets sit "awaiting user" for weeks and nobody closes them;
- receipt printers bounce between desktop support and the point-of-sale supplier, and each pass resets the clock;
- one team gets the new laptops, the printers and the Windows updates, and has the same three people as in spring;
- a VPN certificate expired and forty incidents were closed one by one instead of one problem;
- a queue that nobody owns has tickets that nobody picks up.

The review reads the tickets, the groups and the handoffs together, and turns them into a short list of decisions.
The targets and limits are in `settings.json`; the rules are in `sdbacklog/checks.py`.

## What it checks

| Area | Code | Finding | Severity |
|---|---|---|---|
| Flow | BACKLOG-GROWING | More in than out in each of the last 4 weeks | RED above 10 % of the backlog, AMBER otherwise |
| Age and SLA | SLA-BREACHED | A P1 or P2 ticket past its target (on hold does not count) | RED |
| Age and SLA | AGEING, OLD-TICKETS | A group with a quarter or more of its queue older than 30 days; tickets older than 90 days | RED / AMBER |
| Stuck tickets | NO-UPDATE, HOLD-STALE | No activity for a week; on hold with no activity for 10 days | AMBER |
| Stuck tickets | UNASSIGNED, NO-OWNER | Nobody assigned after a day; a queue with no owner | AMBER |
| Handoffs and reopens | PING-PONG, REOPENS | Open tickets reassigned 3 times or more, with the pairs of groups; a reopen rate above 8 % | AMBER |
| Repeat demand | REPEAT-INCIDENTS, REPEAT-REQUESTS | An incident type at twice its usual month; a request type 40 times in 4 weeks | AMBER |
| Load by team | LOAD-IMBALANCE | Open tickets per person 1.6 times the median of the groups | AMBER |

The limits are this tool's example of an organisation's own, not a standard. [docs/data-format.md](docs/data-format.md) has every rule, column, setting and how the score is calculated.

## Outputs

| File | What |
|---|---|
| `report.html` | Score with its trend, tiles, decisions, every finding by area, the weekly flow, the groups, the open tickets with a finding |
| `backlog-pack.md` | One page for the review: result, decisions, red and amber findings, the flow, the groups, headlines |
| `open-tickets.csv` | Each open ticket with its priority, group, assignee, age, days without activity, whether it is past target, reassignments, reopens and findings |
| `groups.csv` | Each group with its kind, owner, people, open tickets, per person, by age band, past target, on hold and median age |
| `weekly-flow.csv` | In, out, net and open at the end of each week |
| `findings.csv`, `actions.csv` | Every finding with severity, owner and due date; the same as actions with a reference and a done column |

## Try it

```bash
git clone https://github.com/inigogonzalezgarcia/72-service-desk-backlog-ageing.git
cd 72-service-desk-backlog-ageing
python -m sdbacklog demo
```

Open `output/report.html` and `output/backlog-pack.md`.

### The demo data

The demo is a made-up bicycle maker, Adventure Works, with its head office in Valencia, a factory in Vitoria and 24
shops, reviewing its service desk on Friday 4 December 2026: 16 weeks of tickets (2,058), eight resolver groups, one
first-line team run by a nearshore partner and one by the point-of-sale supplier, and the reassignments between them.

Everything is fictional: the company, the people, the tickets and the figures. The problems are placed on purpose:

- **Flow:** demand went up a fifth six weeks ago and capacity did not: 570 in and 496 out in the last four weeks, and 74 more open.
- **Age and SLA:** a shop connection and an ERP interface failure, both P2, past their 24-hour target, the second with nobody assigned; 40 % of the ERP team's queue is older than 30 days, and 24 tickets are older than 90 days.
- **Stuck tickets:** the nearshore first line has 31 tickets waiting for users who stopped answering; 18 tickets in desktop support and 9 at the point-of-sale supplier have not been touched for a week or more; the factory queue has no owner and 10 tickets nobody picked up.
- **Handoffs and reopens:** 23 open tickets have been reassigned three times or more, most of them between desktop support and the point-of-sale supplier; 16.6 % of the nearshore desk's resolutions came back.
- **Repeat demand:** 40 VPN incidents in a month against 8.5 before (an expired certificate), card terminals at twice their usual rate after a supplier update, and 84 password resets and 61 shared folder requests handled one by one.
- **Load by team:** desktop support and the ERP team carry 15.3 and 13.8 open tickets per person, against a median of 6.1.

The result: **RED**; 64 of 218 open tickets (29.4 %) with no finding, 11.6 points down on the last review;
4 red and 21 amber findings and 6 decisions.

## Use it with your own data

1. Export (all read-only):
   ```bash
   export SN_TOKEN=...                                           # or SN_USER and SN_PASSWORD
   python scripts/export_servicenow.py https://example.service-now.com --weeks 16 --out data --handoffs
   ```
   ```bash
   export JIRA_EMAIL=... JIRA_API_TOKEN=...
   python scripts/export_jira_sm.py https://example.atlassian.net --project SD --group-field customfield_10050 --out data
   ```
   Or export a CSV report from your tool with the columns in [docs/data-format.md](docs/data-format.md): the usual names are recognised.
2. Add a `groups.csv` (owner, kind, people, supplier) and adjust `data/settings.json` with your targets, then build the outputs:
   ```bash
   python -m sdbacklog review data/
   ```

The exporters only read, through the documented Table API and Jira REST search, but they have not been run against
every instance (custom states, groups kept in a custom field, audit tables that store group IDs): check the output
against a report from the tool before relying on it. [docs/review-runbook.md](docs/review-runbook.md) has the weekly
cycle and how to clean a queue, fix the routing between two groups and deal with reopens.

The exports contain ticket numbers, categories and the names of the people assigned. Keep them inside your organisation:

- real files at the top level (`tickets*.csv`, `groups*.csv`, `handoffs*.csv`, `settings.json`, `data/`) and the `output/` folder are excluded from Git by `.gitignore`;
- only the fictional files in `sample_data/` are committed;
- the tokens are read from the environment, never written to a file, and no ticket descriptions or user details are exported.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs them on Python 3.10 and 3.12 on every push, checks that the committed sample data is what the simulator writes, and keeps the demo report and a screenshot as build artifacts.

14 tests: priorities, ticket types, open states and date formats; a healthy desk with no findings; a growing backlog, red and amber; critical tickets past target, with on hold stopping the clock; ageing and old tickets; untouched, stale holds and unassigned; group owners, kinds and suppliers; bouncing tickets and their pairs; reopens; repeat incidents as a spike and repeat requests; load per person; the score, the status, the decisions and other column names; the demo end to end; and a deterministic demo.

## Next steps

- Run it every week before the service review, and keep the score as `previous_score`.
- Send each group lead and supplier their part of `actions.csv`.
- Read business hours and the time on hold from the tool, so the targets match the SLA exactly.
- Add the problem records, to check that repeat incidents are linked to an open problem.

## Background

Built from my work on service desk operations:

- process owner for incidents and requests, changes (CAB) and problems, with the dashboards for each;
- following up the backlog, ticket quality and ageing, and support escalations, with offshore teams;
- Jira Service Management and Confluence administration; SLAs and OLAs with providers.

Written from scratch with fictional data; no employer data, systems or exports are used.

## Customisation and contact

Want this adapted to your environment? For example:

- your own tool, states, groups and targets;
- business hours and holds from your SLA definitions;
- a weekly pack for each supplier from the actions;
- the pack in your team's wiki or ticketing tool.

Get in touch:

- Website (contact form): [inigogonzalezgarcia.github.io](https://inigogonzalezgarcia.github.io/about.html#contacto)
- LinkedIn: [linkedin.com/in/igonzalez93](https://www.linkedin.com/in/igonzalez93)

## License

MIT
