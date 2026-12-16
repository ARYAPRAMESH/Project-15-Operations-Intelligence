"""Generate the SUPPLEMENTARY synthetic workforce fixtures for P07 (deterministic, fictional).

The supplied fixture_coverage.csv is used unchanged. These files add the roster and skills evidence it
needs, plus supplementary shifts for one demonstration week. Run: python tools/make_workforce_fixtures.py
"""
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "fixtures"
WEEK = datetime(2026, 11, 23, tzinfo=timezone.utc)  # Monday
# offering -> (skill, team, staff [(ref, name, skill valid_to or None)], required per shift)
PLAN = {
    "identity": ("access-specialist", "identity", [("S-ID-1", "Alex Moreno", None), ("S-ID-2", "Bea Lindqvist", None), ("S-ID-3", "Chidi Obi", None),
                                                   ("S-ID-4", "Dara Kim", None)], 1),
    "developer": ("platform-specialist", "developer", [("S-DV-1", "Elif Kaya", None), ("S-DV-2", "Femi Adeyemi", "2026-11-20T00:00:00Z")], 1),
    "network": ("network-specialist", "network", [("S-NW-1", "Gus Halvorsen", None), ("S-NW-2", "Hana Sato", None), ("S-NW-3", "Ivo Petrov", None)], 1),
    "erp": ("erp-specialist", "erp", [("S-ER-1", "Jade Nwosu", None), ("S-ER-2", "Kai Becker", None), ("S-ER-3", "Lena Rossi", None)], 2),
    "collaboration": ("workplace-specialist", "workplace", [("S-WP-1", "Milo Duarte", None), ("S-WP-2", "Nia Kowalski", None), ("S-WP-3", "Omar Haddad", None)], 1),
    "endpoint": ("endpoint-specialist", "field", [("S-FD-1", "Pia Jansen", None), ("S-FD-2", "Quinn Laurent", None), ("S-FD-3", "Rui Tanaka", None)], 1),
}
SUPPLIED = {("identity", "2026-11-27T08:00:00Z"), ("developer", "2026-11-27T08:00:00Z")}


def z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def shifts():
    for d in range(7):
        day = WEEK + timedelta(days=d)
        yield day.replace(hour=8), day.replace(hour=16)
        if d < 5:
            yield day.replace(hour=16), day.replace(hour=23, minute=59)


def main():
    coverage, roster, skills = [], [], []
    for off, (skill, team, staff, req) in PLAN.items():
        for ref, name, valid_to in staff:
            skills.append({"organization": "demo", "staff_ref": ref, "display_name": name, "team": team, "skill": skill, "offering": off,
                           "level": "specialist", "valid_from": "2026-01-01T00:00:00Z", "valid_to": valid_to or ""})
        for n, (s, e) in enumerate(shifts()):
            weekend = s.weekday() >= 5
            if (off, z(s)) not in SUPPLIED:
                coverage.append({"organization": "demo", "offering": off, "skill": skill, "shift_start": z(s), "shift_end": z(e),
                                 "planned": req, "available": ""})
            if off == "network" and weekend:
                continue  # roster evidence missing for network weekends -> coverage UNKNOWN
            k = 1 if off == "erp" and s.hour == 16 else (1 if off == "developer" else req)  # ERP evenings short by one
            for i in range(k):
                ref = staff[(n + i) % len(staff)][0]
                if off == "developer":
                    ref = "S-DV-2" if s.hour == 8 and s.day == 27 else staff[n % 2][0]  # 27 Nov: only the expired specialist
                roster.append({"organization": "demo", "staff_ref": ref, "offering": off, "shift_start": z(s), "shift_end": z(e)})
    for name, rows in (("synthetic_workforce_coverage.csv", coverage), ("synthetic_roster.csv", roster), ("synthetic_skills.csv", skills)):
        with open(OUT / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(name, len(rows))


if __name__ == "__main__":
    main()
