"""Deterministic SYNTHETIC operational history for the local demo (no real records).

Generates ~90 days of incidents, cases and assignment/status events for the demo
organization in the exact column layout of the supplied P02 fixture contract
(organization, instance, record_type, source_id, offering, opened_at,
source_updated_at, status, resolver [+ optional priority, closed_at, title,
category]). A fixed random seed and fixed anchor time make every run identical.
"""
import random
from datetime import datetime, timedelta, timezone

ANCHOR = datetime(2026, 12, 15, 18, 0, tzinfo=timezone.utc)
DAYS = 90

# offering -> (daily incident rate, daily case rate, resolvers, slowness factor, reassign probability)
PROFILE = {
    "identity": (3.2, 1.2, ["identity", "shared"], 0.8, 0.10),
    "developer": (2.4, 0.9, ["developer", "shared", "local"], 1.9, 0.38),
    "collaboration": (2.0, 0.6, ["workplace", "local"], 0.9, 0.12),
    "network": (1.1, 0.2, ["network"], 1.1, 0.15),
    "erp": (1.0, 0.7, ["erp", "shared"], 1.6, 0.30),
    "endpoint": (2.6, 0.5, ["field", "local"], 1.0, 0.18),
}
TITLES = {
    "identity": ["Password reset loop", "MFA enrolment failure", "Account locked after policy change", "SSO redirect error",
                 "Group membership not applied", "Access request stuck in approval"],
    "developer": ["Pipeline agent offline", "Artifact feed timeout", "Build cache corruption", "Repository permission drift",
                  "Test environment unavailable", "Secrets rotation broke deploy"],
    "collaboration": ["Mailbox quota exceeded", "Shared calendar not syncing", "Meeting room booking error",
                      "Team site permission issue", "Distribution list missing members"],
    "network": ["VPN tunnel drops", "Branch office latency", "Wi-Fi authentication failure", "DNS resolution slow"],
    "erp": ["Invoice posting error", "Period close job failed", "Vendor master sync delay", "Report timeout in finance module"],
    "endpoint": ["Laptop will not boot", "Printer queue stalled", "Device compliance failure", "Docking station not detected",
                 "Software install request"],
}
CATEGORIES = {"identity": "Access", "developer": "Platform", "collaboration": "Productivity", "network": "Connectivity",
              "erp": "Business application", "endpoint": "Hardware"}
PRIORITY_WEIGHTS = [("P1", 0.04), ("P2", 0.16), ("P3", 0.50), ("P4", 0.30)]
BASE_HOURS = {"P1": 5, "P2": 16, "P3": 40, "P4": 80}
OPEN_STATUSES = ["Open", "In Progress", "On Hold", "Assigned"]


def _priority(rng):
    x, acc = rng.random(), 0.0
    for p, w in PRIORITY_WEIGHTS:
        acc += w
        if x <= acc:
            return p
    return "P4"


def _fmt(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate(seed=1515):
    rng = random.Random(seed)
    records, events = [], []
    counter = {"incident": 3000, "case": 7000}
    start = ANCHOR - timedelta(days=DAYS)
    for day in range(DAYS):
        d0 = start + timedelta(days=day)
        weekend = d0.weekday() >= 5
        trend = 1.0 + 0.35 * (day / DAYS) if True else 1.0  # demand grows over the quarter
        for offering, (inc_rate, case_rate, resolvers, slow, reassign) in PROFILE.items():
            # developer degrades in the last month to give the portfolio a visible story
            slow_now = slow * (1.6 if offering == "developer" and day > 60 else 1.0)
            for rtype, rate in (("incident", inc_rate), ("case", case_rate)):
                lam = rate * trend * (0.35 if weekend else 1.0)
                n = int(lam) + (1 if rng.random() < lam - int(lam) else 0)
                for _ in range(n):
                    counter[rtype] += 1
                    sid = ("INC" if rtype == "incident" else "CS") + str(counter[rtype])
                    opened = d0 + timedelta(hours=rng.uniform(7, 19), minutes=rng.randint(0, 59))
                    pri = _priority(rng)
                    hours = BASE_HOURS[pri] * slow_now * rng.lognormvariate(0, 0.55)
                    if rtype == "case":
                        hours *= 1.4
                    pause = None
                    if rng.random() < 0.12:  # waiting on the customer / a third party: an on-hold period
                        pause = (opened + timedelta(hours=hours * 0.3), rng.uniform(4, 36))
                        hours += pause[1]
                    closed = opened + timedelta(hours=hours)
                    is_closed = closed < ANCHOR - timedelta(hours=2)
                    resolver = resolvers[0]
                    eid = 0
                    if rng.random() < reassign and len(resolvers) > 1:  # a handoff needs a second team
                        hops = 1 + (1 if rng.random() < 0.35 else 0)
                        current = resolvers[0]
                        for h in range(hops):
                            nxt = rng.choice([r for r in resolvers if r != current] or [current])
                            at = opened + timedelta(hours=hours * (h + 1) / (hops + 2))
                            if at < ANCHOR:
                                eid += 1
                                events.append({"organization": "demo", "instance": "synthetic", "record_type": rtype,
                                               "source_id": sid, "event_id": f"{sid}-A{eid}", "event_at": _fmt(at),
                                               "event_type": "assignment", "from_value": current, "to_value": nxt})
                                current = nxt
                        resolver = current
                    on_hold_now = False
                    if pause and pause[0] < ANCHOR:
                        resume = pause[0] + timedelta(hours=pause[1])
                        eid += 1
                        events.append({"organization": "demo", "instance": "synthetic", "record_type": rtype,
                                       "source_id": sid, "event_id": f"{sid}-P{eid}", "event_at": _fmt(pause[0]),
                                       "event_type": "status", "from_value": "in_progress", "to_value": "on_hold"})
                        if resume < ANCHOR:
                            eid += 1
                            events.append({"organization": "demo", "instance": "synthetic", "record_type": rtype,
                                           "source_id": sid, "event_id": f"{sid}-R{eid}", "event_at": _fmt(resume),
                                           "event_type": "status", "from_value": "on_hold", "to_value": "in_progress"})
                        else:
                            on_hold_now = True
                    if is_closed:
                        eid += 1
                        events.append({"organization": "demo", "instance": "synthetic", "record_type": rtype,
                                       "source_id": sid, "event_id": f"{sid}-S{eid}", "event_at": _fmt(closed),
                                       "event_type": "status", "from_value": "open", "to_value": "closed"})
                    updated = closed if is_closed else min(ANCHOR - timedelta(minutes=30),
                                                             opened + timedelta(hours=rng.uniform(1, 30)))
                    unmapped = rng.random() < 0.015
                    records.append({
                        "organization": "demo", "instance": "synthetic", "record_type": rtype, "source_id": sid,
                        "offering": offering, "opened_at": _fmt(opened), "source_updated_at": _fmt(updated),
                        "status": ("Closed" if rng.random() < 0.7 else "Resolved") if is_closed else ("On Hold" if on_hold_now else rng.choice(OPEN_STATUSES)),
                        "resolver": "Contractor Pool" if unmapped else resolver,
                        "priority": "" if rng.random() < 0.02 else pri,
                        "closed_at": _fmt(closed) if is_closed and rng.random() > 0.05 else "",
                        "title": rng.choice(TITLES[offering]), "category": CATEGORIES[offering],
                    })
    return records, events
