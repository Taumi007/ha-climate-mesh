"""Heat and its cost per room and source, by day: the weekly and monthly report.

Every evaluation adds what each room's sources gave since the last one
(power × time, at most ``MAX_STEP`` so a restart or a gap counts nothing):

* ``split``: heat from the split, its electricity at the electricity price;
* ``radiator`` and ``floor``: heat at the price of the circuit's heat
  (district heating, or a central heat pump's when there is one);
* ``heater``: electric heater, its heat is its electricity;
* ``fuel``: diesel or oil heater, heat only (the fuel's price is not known);
* ``ventilation``: warm supply air of a central ventilation unit, its
  heater's electricity (shared by airflow) at the electricity price.

The comparison: the same heat (without the fuel heater) at the circuit's
price, as if the radiators had done it all. The difference is what the
choice of the source saved (negative: what it cost extra).

Days are local dates ("YYYY-MM-DD"); ``KEEP_DAYS`` of them are kept.
Pure functions: the caller keeps ``state`` and stores it.
"""

from __future__ import annotations

from datetime import date, timedelta

MAX_STEP = 600.0  # s counted at most between two evaluations
KEEP_DAYS = 400
SOURCES = ("split", "radiator", "floor", "heater", "fuel", "ventilation")
PRICED_BY_HEAT = ("radiator", "floor")
ELECTRIC = ("split", "heater", "ventilation")


def new_state() -> dict:
    return {"days": {}, "last": None, "sent": {}}


def add(
    state: dict,
    now: float,
    day: str,
    rooms: dict[str, dict[str, tuple[float | None, float | None]]],
    *,
    electricity_price: float | None,
    heat_price: float | None,
) -> None:
    """Count the time since the last call.

    ``rooms``: room id -> source -> (heat W, electricity W); electricity is
    only used for the split and the ventilation unit (a heater's
    electricity is its heat).
    """
    last = state.get("last")
    state["last"] = now
    if last is None or now <= last:
        return
    hours = min(now - last, MAX_STEP) / 3600.0
    days = state.setdefault("days", {})
    book = days.setdefault(day, {})
    for room_id, sources in rooms.items():
        for source, (heat_w, elec_w) in sources.items():
            if source not in SOURCES or not heat_w or heat_w <= 0:
                continue
            heat = heat_w / 1000.0 * hours
            elec = None
            cost = None
            if source in ("split", "ventilation"):
                elec = (elec_w or 0.0) / 1000.0 * hours if elec_w and elec_w > 0 else None
                if elec is not None and electricity_price is not None:
                    cost = elec * electricity_price
            elif source == "heater":
                elec = heat
                if electricity_price is not None:
                    cost = heat * electricity_price
            elif source in PRICED_BY_HEAT and heat_price is not None:
                cost = heat * heat_price
            entry = book.setdefault(room_id, {}).setdefault(
                source, {"heat": 0.0, "elec": 0.0, "cost": 0.0, "ref": 0.0}
            )
            entry["heat"] += heat
            if elec:
                entry["elec"] += elec
            if cost is not None:
                entry["cost"] += cost
            if source != "fuel" and heat_price is not None:
                entry["ref"] += heat * heat_price
    _prune(days, day)


def spread_split(
    rooms: dict[str, dict[str, tuple[float | None, float | None]]],
    reach: dict[str, dict[str, float]],
) -> None:
    """Book a split's heat in the rooms it warms, not only in its own room.

    ``reach``: owner room id -> neighbour room id -> share of the split's
    output reaching it (core/graph.py ``reach``). The shares are weights, not
    fractions of the output (the best path of each room, so they can add up
    to more than one): the owner weighs 1, every neighbour its share, and
    heat and electricity are divided in that proportion.
    """
    moves: list[tuple[str, float, float | None]] = []
    for owner, targets in reach.items():
        heat_w, elec_w = rooms.get(owner, {}).get("split", (None, None))
        targets = {r: s for r, s in targets.items() if r != owner and r in rooms and s > 0}
        if not heat_w or heat_w <= 0 or not targets:
            continue
        total = 1.0 + sum(targets.values())
        rooms[owner]["split"] = (heat_w / total, elec_w / total if elec_w else elec_w)
        for room_id, share in targets.items():
            moves.append(
                (room_id, heat_w * share / total, elec_w * share / total if elec_w else None)
            )
    for room_id, heat, elec in moves:
        old_heat, old_elec = rooms[room_id].get("split", (None, None))
        rooms[room_id]["split"] = (
            (old_heat if old_heat and old_heat > 0 else 0.0) + heat,
            (old_elec or 0.0) + elec if elec is not None or old_elec else None,
        )


def _prune(days: dict, today: str) -> None:
    if len(days) <= KEEP_DAYS:
        return
    oldest = (date.fromisoformat(today) - timedelta(days=KEEP_DAYS)).isoformat()
    for d in [d for d in days if d < oldest]:
        del days[d]


def summary(state: dict, start: date, end: date) -> dict:
    """Totals from ``start`` up to and including ``end``."""
    rooms: dict[str, dict] = {}
    sources: dict[str, dict] = {}
    total = {"heat": 0.0, "elec": 0.0, "cost": 0.0, "ref": 0.0}
    days = 0
    for day, book in state.get("days", {}).items():
        d = date.fromisoformat(day)
        if not start <= d <= end:
            continue
        days += 1
        for room_id, by_source in book.items():
            room = rooms.setdefault(room_id, {"heat": 0.0, "cost": 0.0, "sources": {}})
            for source, e in by_source.items():
                room["heat"] += e["heat"]
                room["cost"] += e["cost"]
                room["sources"][source] = room["sources"].get(source, 0.0) + e["heat"]
                s = sources.setdefault(source, {"heat": 0.0, "elec": 0.0, "cost": 0.0})
                for k in ("heat", "elec", "cost"):
                    s[k] += e.get(k, 0.0)
                for k in total:
                    total[k] += e.get(k, 0.0)
    # The fuel heater has neither a cost nor a comparison (its price is unknown).
    saved = total["ref"] - total["cost"]
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "days": days,
        "heat": round(total["heat"], 1),
        "electricity": round(total["elec"], 1),
        "cost": round(total["cost"], 2),
        "reference": round(total["ref"], 2),
        "saved": round(saved, 2),
        "sources": {
            k: {kk: round(vv, 2 if kk == "cost" else 1) for kk, vv in v.items()}
            for k, v in sources.items()
        },
        "rooms": {
            rid: {
                "heat": round(r["heat"], 1),
                "cost": round(r["cost"], 2),
                "sources": {k: round(v, 1) for k, v in r["sources"].items()},
            }
            for rid, r in rooms.items()
        },
    }


def periods(today: date) -> dict[str, tuple[date, date]]:
    """This and last week (Monday to Sunday), this and last month."""
    monday = today - timedelta(days=today.weekday())
    first = today.replace(day=1)
    last_month_end = first - timedelta(days=1)
    return {
        "this_week": (monday, today),
        "last_week": (monday - timedelta(days=7), monday - timedelta(days=1)),
        "this_month": (first, today),
        "last_month": (last_month_end.replace(day=1), last_month_end),
    }


def due(state: dict, today: date, which: str) -> str | None:
    """The report to send now: the key of a finished week or month not sent yet.

    ``which``: "weekly", "monthly", "both" or "off". Sent on Monday for the
    last week, on the 1st for the last month; only once, and only when the
    ledger has data for it.
    """
    sent = state.setdefault("sent", {})
    if which in ("weekly", "both") and today.weekday() == 0:
        start, _ = periods(today)["last_week"]
        key = f"week:{start.isoformat()}"
        if sent.get("week") != key and _has(state, *periods(today)["last_week"]):
            return key
    if which in ("monthly", "both") and today.day == 1:
        start, _ = periods(today)["last_month"]
        key = f"month:{start.isoformat()[:7]}"
        if sent.get("month") != key and _has(state, *periods(today)["last_month"]):
            return key
    return None


def mark_sent(state: dict, key: str) -> None:
    state.setdefault("sent", {})["week" if key.startswith("week:") else "month"] = key


def _has(state: dict, start: date, end: date) -> bool:
    return any(start <= date.fromisoformat(d) <= end for d in state.get("days", {}))
