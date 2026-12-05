# Data format

Everything is read from CSV files (comma or semicolon, UTF-8 or UTF-16) in one folder. Column names are matched
case-insensitively, and the common names used by ServiceNow, Jira Service Management and generic exports are accepted.
Only `tickets.csv` is required. Dates can be `2026-12-04 17:00:00`, ISO 8601 with or without a time zone, or
`04/12/2026 17:00`.

## tickets.csv: one row per ticket

Every open ticket, plus the tickets opened in the last 16 weeks (12 for the flow and 4 more for the repeat check).

| Column | Also accepted | Notes |
|---|---|---|
| Number | Key, Ticket, ID | Required |
| Type | Issue Type, Ticket type, Class | Anything with "request", "req", "ritm" or "service" is a request; the rest are incidents |
| Priority | | `1 - Critical`, `P2`, `High`, `Medium`... become 1 to 4 |
| State | Status | Open unless it says resolved, closed, done, cancelled, complete or fulfilled |
| On hold reason | Hold reason, Pending reason, Waiting for | A value (or a state with hold, pending, waiting or awaiting) means on hold |
| Assignment group | Group, Assigned group, Team, Queue | `(no group)` when empty |
| Assigned to | Assignee | Empty means unassigned |
| Category | Request type, Subcategory, Component | Used for repeat demand |
| Service | Business service, Affected service, Configuration item, CI | |
| Opened | Created, Opened at | Required |
| Updated | Last updated | The last activity; the opened date when missing |
| Resolved | Resolved at, Resolution date, Closed | Ignored when the state says the ticket is open again |
| Reassignment count | Reassignments, Group changes | |
| Reopen count | Reopens, Reopened | |
| Location | Site, Office | Kept in the output only |

## groups.csv: the resolver groups (optional)

| Column | Notes |
|---|---|
| Group | As in the tickets |
| Owner | The person who answers for the queue; without it the group lead in `settings.json` is used, and NO-OWNER is raised |
| Kind | `internal`, `vendor` (or supplier, partner) or `offshore` (or nearshore) |
| People | Agents working the queue, for the load per person |
| Supplier | Shown next to the group in findings, and the action becomes "raise it with the supplier" |

## handoffs.csv: reassignments between groups (optional)

`Number, From, To, At`: one row per change of assignment group. Used to name the pairs of groups that pass bouncing
tickets back and forth.

## settings.json

| Setting | Default | What |
|---|---|---|
| organisation, review | | Name, and the date and time of the review (now if left out) |
| sla_hours | `{"1": 4, "2": 24, "3": 120, "4": 240}` | Resolution target per priority, in calendar hours |
| age_bands | `[7, 30, 90]` | The age columns in groups.csv |
| flow_weeks | 12 | Weeks in the flow table |
| growth_weeks, growth_red_pct | 4, 10 | Inflow above outflow this many weeks in a row; RED when the growth is above this % of today's backlog |
| ageing_amber_pct, ageing_red_pct | 25, 40 | Share of a group's open tickets older than 30 days (groups with 20 open or more) |
| old_days | 90 | Older than this: OLD-TICKETS |
| no_update_days | 7 | Open, not on hold, no activity for this long |
| hold_days | 10 | On hold with no activity for this long |
| unassigned_hours | 24 | Open, not on hold, with nobody assigned for this long |
| bounce, bounce_min | 3, 10 | Reassignments for a ticket to count as bouncing, and how many to report it |
| reopen_pct, reopen_min | 8, 20 | Share of a group's resolutions in the last 30 days that came back, judged from this many resolutions |
| repeat_incidents, spike_factor | 15, 2 | Incidents with the same category and service in 30 days, and how many times their usual month |
| repeat_requests | 40 | Requests of the same type in 4 weeks |
| load_factor | 1.6 | Open tickets per person this many times the median of the groups (and 20 open or more) |
| score_amber, score_red | 85, 70 | The status from the score |
| previous_score | | The last review's score, for the trend |
| owners | desk, itsm, problem | Who owns the findings that are not a group's |

## The checks

| Area | Code | Rule | Severity | Owner |
|---|---|---|---|---|
| Flow | BACKLOG-GROWING | Inflow above outflow in each of the last `growth_weeks` weeks | RED above `growth_red_pct` % of the backlog, else AMBER | desk |
| Age and SLA | SLA-BREACHED | P1 or P2, open, not on hold, past `sla_hours` (one finding each); P3 and P4 past target count against the ticket and appear in AGEING | RED | group owner |
| Age and SLA | AGEING | A group's share of open tickets older than 30 days | RED / AMBER | group owner |
| Age and SLA | OLD-TICKETS | Open tickets older than `old_days`, per group | AMBER | group owner |
| Stuck tickets | NO-UPDATE | Open, not on hold, no activity for `no_update_days`, per group | AMBER | group owner |
| Stuck tickets | HOLD-STALE | On hold with no activity for `hold_days`, per group | AMBER | group owner |
| Stuck tickets | UNASSIGNED | Not on hold, nobody assigned for `unassigned_hours`, per group | AMBER | group owner |
| Stuck tickets | NO-OWNER | Groups with open tickets and no owner in groups.csv | AMBER | itsm |
| Handoffs and reopens | PING-PONG | Open tickets reassigned `bounce` times or more, with the pairs from handoffs.csv | AMBER | itsm |
| Handoffs and reopens | REOPENS | A group's reopen rate over the last 30 days | AMBER | group owner |
| Repeat demand | REPEAT-INCIDENTS | Same category and service, `repeat_incidents` in 30 days and `spike_factor` times the usual month | AMBER | problem |
| Repeat demand | REPEAT-REQUESTS | Same request type `repeat_requests` times in 4 weeks | AMBER | itsm |
| Load by team | LOAD-IMBALANCE | Open per person `load_factor` times the median | AMBER | desk |

Due dates: today for a critical ticket past target, three days for other red findings, two weeks for amber ones.

## The score

The share of open tickets with no finding of their own: not past target (any priority), not older than `old_days`, not
untouched, not stale on hold, assigned, and not bouncing. Group-level findings (ageing, reopens, load, repeat demand)
do not change the score, but they do change the status: any red finding makes it RED, any amber one AMBER, and the
score alone makes it RED below `score_red` or AMBER below `score_amber`.
