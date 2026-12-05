"""Read-only export from Jira Service Management (Cloud) for sdbacklog: tickets.csv and handoffs.csv.

Uses GET /rest/api/3/search/jql with a JQL query and the changelog. Jira has no built-in "assignment group": pass the
field your service desk uses for it (a Team or a custom select field) with --group-field, or the assignee's team is
left as the project name. Credentials come from the environment, never from a file:
  JIRA_EMAIL and JIRA_API_TOKEN, for an account that can browse the project.

  python scripts/export_jira_sm.py https://example.atlassian.net --project SD --group-field customfield_10050 --weeks 16 --out data
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HEADER = ["Number", "Type", "Priority", "State", "On hold reason", "Assignment group", "Assigned to", "Category", "Service", "Opened", "Updated",
          "Resolved", "Reassignment count", "Reopen count", "Location"]
WAITING = ("waiting for customer", "pending", "on hold", "waiting for")


def name(v) -> str:
    if isinstance(v, dict):
        return v.get("value") or v.get("name") or v.get("displayName") or ""
    if isinstance(v, list):
        return ", ".join(name(x) for x in v)
    return "" if v is None else str(v)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site", help="https://<name>.atlassian.net")
    p.add_argument("--project", required=True)
    p.add_argument("--group-field", help="field id of the resolver group, e.g. customfield_10050")
    p.add_argument("--weeks", type=int, default=16)
    p.add_argument("--out", type=Path, default=Path("data"))
    a = p.parse_args()
    email, token = os.environ.get("JIRA_EMAIL"), os.environ.get("JIRA_API_TOKEN")
    if not (email and token):
        sys.exit("set JIRA_EMAIL and JIRA_API_TOKEN")
    hdr = {"Authorization": "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode(), "Accept": "application/json"}
    gf = a.group_field
    fields = ["issuetype", "priority", "status", "assignee", "created", "updated", "resolutiondate", "components", "customfield_10010"] + ([gf] if gf else [])
    jql = f'project = "{a.project}" AND (resolution = Unresolved OR created >= -{a.weeks}w) ORDER BY created ASC'
    tickets, handoffs, token_ = [], [], None
    while True:
        q = {"jql": jql, "fields": ",".join(fields), "expand": "changelog", "maxResults": 100}
        if token_:
            q["nextPageToken"] = token_
        req = urllib.request.Request(f"{a.site.rstrip('/')}/rest/api/3/search/jql?{urllib.parse.urlencode(q)}", headers=hdr)
        with urllib.request.urlopen(req, timeout=60) as r:
            page = json.load(r)
        for it in page.get("issues", []):
            f = it["fields"]
            group = name(f.get(gf)) if gf else a.project
            moves, reopens = [], 0
            for h in (it.get("changelog") or {}).get("histories", []):
                for x in h.get("items", []):
                    if gf and x.get("fieldId") == gf and x.get("fromString") and x.get("toString"):
                        moves.append([it["key"], x["fromString"], x["toString"], h["created"]])
                    if x.get("field") == "resolution" and x.get("fromString") and not x.get("toString"):
                        reopens += 1
            handoffs += moves
            status = name(f.get("status"))
            rt = (f.get("customfield_10010") or {}).get("requestType", {}).get("name", "") if isinstance(f.get("customfield_10010"), dict) else ""
            tickets.append([it["key"], name(f.get("issuetype")), name(f.get("priority")), status,
                            status if any(w in status.lower() for w in WAITING) else "", group, name(f.get("assignee")), rt or name(f.get("components")), "",
                            f.get("created"), f.get("updated"), f.get("resolutiondate") or "", len(moves), reopens, ""])
        token_ = page.get("nextPageToken")
        if not token_ or page.get("isLast"):
            break
    a.out.mkdir(parents=True, exist_ok=True)
    for fname, header, rows in (("tickets.csv", HEADER, tickets), ("handoffs.csv", ["Number", "From", "To", "At"], handoffs)):
        with open(a.out / fname, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        print(f"{a.out / fname}: {len(rows)} rows")
    print("Add groups.csv (group, owner, kind, people, supplier) and settings.json with your targets, then: python -m sdbacklog review " + str(a.out))


if __name__ == "__main__":
    main()
