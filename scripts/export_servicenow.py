"""Read-only export from ServiceNow for sdbacklog: tickets.csv (incidents and requested items opened in the last weeks,
plus everything still open) and, with --handoffs, handoffs.csv (assignment group changes from the audit history).

Uses the Table API with GET only. Credentials come from the environment, never from a file:
  SN_TOKEN (OAuth bearer token), or SN_USER and SN_PASSWORD (basic authentication),
for an account with read access to incident, sc_req_item and, for --handoffs, sys_audit.

  python scripts/export_servicenow.py https://example.service-now.com --weeks 16 --out data [--handoffs]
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

FIELDS = ["number", "priority", "state", "hold_reason", "assignment_group", "assigned_to", "category", "business_service", "opened_at",
          "sys_updated_on", "resolved_at", "reassignment_count", "reopen_count", "location", "sys_id"]
HEADER = ["Number", "Type", "Priority", "State", "On hold reason", "Assignment group", "Assigned to", "Category", "Service", "Opened", "Updated",
          "Resolved", "Reassignment count", "Reopen count", "Location"]


def auth() -> str:
    if os.environ.get("SN_TOKEN"):
        return "Bearer " + os.environ["SN_TOKEN"]
    user, pw = os.environ.get("SN_USER"), os.environ.get("SN_PASSWORD")
    if not (user and pw):
        sys.exit("set SN_TOKEN, or SN_USER and SN_PASSWORD")
    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()


def get(base: str, table: str, query: str, fields: list[str], hdr: str) -> list[dict]:
    rows, offset = [], 0
    while True:
        qs = urllib.parse.urlencode({"sysparm_query": query, "sysparm_fields": ",".join(fields), "sysparm_display_value": "true",
                                     "sysparm_exclude_reference_link": "true", "sysparm_limit": 1000, "sysparm_offset": offset})
        req = urllib.request.Request(f"{base.rstrip('/')}/api/now/table/{table}?{qs}", headers={"Authorization": hdr, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            batch = json.load(r)["result"]
        rows += batch
        if len(batch) < 1000:
            return rows
        offset += 1000


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("instance", help="https://<name>.service-now.com")
    p.add_argument("--weeks", type=int, default=16, help="weeks of history (12 for the flow, plus 4 for the repeat check)")
    p.add_argument("--out", type=Path, default=Path("data"))
    p.add_argument("--handoffs", action="store_true", help="also read assignment group changes from sys_audit (slower)")
    a = p.parse_args()
    hdr = auth()
    a.out.mkdir(parents=True, exist_ok=True)
    query = f"active=true^ORopened_at>=javascript:gs.weeksAgoStart({a.weeks})"
    out = []
    for table, kind in (("incident", "Incident"), ("sc_req_item", "Request")):
        fields = [f for f in FIELDS if not (table == "sc_req_item" and f in ("hold_reason", "category", "business_service", "reopen_count"))]
        for r in get(a.instance, table, query, fields + (["cat_item"] if table == "sc_req_item" else []), hdr):
            out.append([r.get("number"), kind, r.get("priority"), r.get("state"), r.get("hold_reason", ""), r.get("assignment_group"), r.get("assigned_to"),
                        r.get("category") or r.get("cat_item", ""), r.get("business_service", ""), r.get("opened_at"), r.get("sys_updated_on"),
                        r.get("resolved_at") or "", r.get("reassignment_count") or 0, r.get("reopen_count") or 0, r.get("location", ""), r.get("sys_id")])
    with open(a.out / "tickets.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(row[:-1] for row in out)
    print(f"{a.out / 'tickets.csv'}: {len(out)} tickets")
    if a.handoffs:
        number = {row[-1]: row[0] for row in out}
        audit = get(a.instance, "sys_audit", f"fieldname=assignment_group^tablenameINincident,sc_req_item^sys_created_on>=javascript:gs.weeksAgoStart({a.weeks})",
                    ["documentkey", "oldvalue", "newvalue", "sys_created_on"], hdr)
        rows = [[number[x["documentkey"]], x["oldvalue"], x["newvalue"], x["sys_created_on"]] for x in audit if x.get("oldvalue") and x["documentkey"] in number]
        with open(a.out / "handoffs.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Number", "From", "To", "At"])
            w.writerows(rows)
        print(f"{a.out / 'handoffs.csv'}: {len(rows)} handoffs (sys_audit stores group sys_ids: map them to names if your instance does not)")
    print("Add groups.csv (group, owner, kind, people, supplier) and settings.json with your targets, then: python -m sdbacklog review " + str(a.out))


if __name__ == "__main__":
    main()
