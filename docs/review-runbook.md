# Running the backlog review

## Every week (30 minutes, with each group's lead and the suppliers' service managers)

1. Export the tickets (and the handoffs, if your tool keeps them) and run `python -m sdbacklog review data/`.
2. Open `backlog-pack.md`: the result, the decisions and the red findings first.
3. Critical tickets past target: the owner leaves the meeting with a plan and a time for each.
4. Each group's five oldest tickets, by number: resolve, escalate, turn into a problem or a project, or close with the user's agreement.
5. Send each owner their part of `actions.csv` and keep `previous_score` in `settings.json` for the next week.

## Cleaning a queue

- Agree the rules in writing with the service owner before closing anything: duplicates, requests already done some other way, and tickets on hold for the user after three reminders.
- Close with a message that says why and how to reopen.
- Expect 10 to 20 % of a neglected backlog to go this way. It is not work done: they were never real work.

## When tickets bounce between two groups

- Read five of the bouncing tickets together with both leads.
- Write the rule (who keeps what), with two or three examples, in the routing guide and the categories of the tool.
- Check PING-PONG for that pair again in four weeks.

## When a group's resolutions come back

- Resolve only after the user confirms, or after the agreed days with no reply (the tool can close them automatically).
- Look at the reopened tickets by category: one or two categories usually explain most of them.
- With a supplier, the reopen rate goes into the monthly service review next to the resolution times.

## Repeat demand

- REPEAT-INCIDENTS: open a problem, publish the workaround as a known error, and link the incidents.
- REPEAT-REQUESTS: a form with automatic approval and fulfilment, or a self-service article, removes them from the queue.

## Capacity

- BACKLOG-GROWING with LOAD-IMBALANCE in one or two groups is a capacity question for those groups, not for the whole desk.
- Decide with the numbers from `groups.csv` and `weekly-flow.csv`, and check again in four weeks.

## What to keep as evidence

The pack, `findings.csv` and `actions.csv` of each review, with the decisions taken and their owners.
