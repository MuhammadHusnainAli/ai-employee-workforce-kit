"""Offboarding: who hears about it, and where the leaver's reports go. No I/O.

When someone leaves, its team and its leads are told:

- its direct reports (they get a new manager),
- its peers, the others under the same manager,
- every manager above it, up to the head of its department; with no department (or a head not
  above it), up to the co-CEO.

Its reports move to its own manager, so nobody is left reporting to someone who is gone.
"""

from __future__ import annotations

from core_python.workforce.domain.org import Member


def to_inform(members: dict[str, Member], heads: dict[str, str | None], who: str) -> list[str]:
    """Who to tell that `who` is leaving, in order: reports, peers, then leads upwards. Only
    active employees; never `who` itself."""
    me = members[who]
    out: list[str] = []

    def add(eid: str | None) -> None:
        m = members.get(eid or "")
        if m is not None and m.employee_id != who and m.status == "active" and eid not in out:
            out.append(m.employee_id)

    for m in sorted(members.values(), key=lambda x: x.employee_id):
        if m.manager_id == who:
            add(m.employee_id)
    if me.manager_id:
        for m in sorted(members.values(), key=lambda x: x.employee_id):
            if m.manager_id == me.manager_id:
                add(m.employee_id)
    head = heads.get(me.department_id) if me.department_id else None
    seen: set[str] = set()
    up = me.manager_id
    while up and up not in seen:
        seen.add(up)
        add(up)
        lead = members.get(up)
        if lead is None or up == head or lead.is_co_ceo:
            break
        up = lead.manager_id
    return out
