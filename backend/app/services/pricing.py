"""Pricing and occupancy rules. Pure functions only (no DB) so they are easy to unit test.

Money is integer paise everywhere. Nightly room prices are rounded to whole rupees.

nightly_price = base (or date override)
              x floor band %  x weekend % (Fri/Sat nights)  x season % (highest match)
              + extra adult / extra bed / child charges
              + meal plan price x people eating
              - rate plan discount %
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

WEEKEND_NIGHTS = {4, 5}  # Friday and Saturday nights


# --------------------------------------------------------------------------- inputs


@dataclass(frozen=True)
class ChildRule:
    age_from: int
    age_to: int
    charge_type: str  # free | child | adult
    price: int = 0  # paise per night for "child"


@dataclass(frozen=True)
class RoomCaps:
    max_adults: int
    max_children: int
    max_occupancy: int
    extra_beds_allowed: int
    base_price: int
    extra_adult_price: int = 0
    extra_bed_price: int = 0


@dataclass(frozen=True)
class PlanInfo:
    meal_price_per_person: int = 0
    discount_pct: int = 0


@dataclass(frozen=True)
class Season:
    start: date
    end: date  # inclusive
    multiplier_pct: int


@dataclass(frozen=True)
class Override:
    price: int | None = None
    min_stay: int | None = None
    closed: bool = False


@dataclass
class RateContext:
    weekend_pct: int = 100
    seasons: list[Season] = field(default_factory=list)
    overrides: dict[date, Override] = field(default_factory=dict)


@dataclass(frozen=True)
class Party:
    adults: int
    children_ages: tuple[int, ...] = ()


# --------------------------------------------------------------------------- occupancy


@dataclass(frozen=True)
class Occupancy:
    fits: bool
    reason: str | None
    effective_adults: int  # adults + children charged as adults
    paying_children: int
    free_children: int
    extra_adults: int
    extra_child_beds: int
    child_charge_per_night: int

    @property
    def extra_beds(self) -> int:
        return self.extra_adults + self.extra_child_beds

    @property
    def persons_eating(self) -> int:
        return self.effective_adults + self.paying_children


def classify_child(age: int, rules: list[ChildRule]) -> ChildRule:
    for rule in rules:
        if rule.age_from <= age <= rule.age_to:
            return rule
    # no matching rule: treat 12+ as adults, younger as paying children with no charge
    return ChildRule(age, age, "adult" if age >= 12 else "child", 0)


def occupancy_for(caps: RoomCaps, party: Party, rules: list[ChildRule]) -> Occupancy:
    """Free children (e.g. 0-5) don't need a bed and don't count against capacity."""
    adult_like = paying = free = 0
    child_prices: list[int] = []
    for age in party.children_ages:
        rule = classify_child(age, rules)
        if rule.charge_type == "adult":
            adult_like += 1
        elif rule.charge_type == "free":
            free += 1
        else:
            paying += 1
            child_prices.append(rule.price)
    eff_adults = party.adults + adult_like
    extra_adults = max(0, eff_adults - caps.max_adults)
    extra_child_beds = max(0, paying - caps.max_children)
    # total occupancy also limited: extra people beyond max_occupancy need extra beds
    over_total = max(0, eff_adults + paying - caps.max_occupancy)
    if over_total > extra_adults + extra_child_beds:
        extra_child_beds += over_total - (extra_adults + extra_child_beds)

    reason = None
    if party.adults < 1:
        reason = "At least one adult is required per room."
    elif extra_adults + extra_child_beds > caps.extra_beds_allowed:
        reason = "Too many guests for this room."
    # children on an extra bed pay the extra-bed price instead of the child charge
    charged_children = max(0, paying - extra_child_beds)
    child_charge_total = sum(sorted(child_prices, reverse=True)[:charged_children])
    return Occupancy(
        fits=reason is None,
        reason=reason,
        effective_adults=eff_adults,
        paying_children=paying,
        free_children=free,
        extra_adults=extra_adults,
        extra_child_beds=extra_child_beds,
        child_charge_per_night=child_charge_total,
    )


POINT_VALUE = 100  # paise: 1 loyalty point = ₹1 off


# --------------------------------------------------------------------------- nightly prices


def round_rupee(paise: float) -> int:
    return round(paise / 100.0) * 100


def stay_dates(check_in: date, check_out: date) -> list[date]:
    return [check_in + timedelta(days=i) for i in range((check_out - check_in).days)]


def season_pct(d: date, seasons: list[Season]) -> int:
    matches = [s.multiplier_pct for s in seasons if s.start <= d <= s.end]
    return max(matches) if matches else 100


def stay_restriction(check_in: date, check_out: date, ctx: RateContext) -> str | None:
    """Closed dates or minimum-stay rules that block this stay, else None."""
    nights = (check_out - check_in).days
    for d in stay_dates(check_in, check_out):
        o = ctx.overrides.get(d)
        if o and o.closed:
            return f"Not available on {d:%d %b}."
    arrival = ctx.overrides.get(check_in)
    if arrival and arrival.min_stay and nights < arrival.min_stay:
        return f"Minimum stay is {arrival.min_stay} nights for this arrival date."
    return None


def nightly_prices(
    caps: RoomCaps,
    plan: PlanInfo,
    band_pct: int,
    occ: Occupancy,
    check_in: date,
    check_out: date,
    ctx: RateContext,
) -> list[tuple[date, int]]:
    out: list[tuple[date, int]] = []
    for d in stay_dates(check_in, check_out):
        o = ctx.overrides.get(d)
        base = o.price if o and o.price is not None else caps.base_price
        weekend = ctx.weekend_pct if d.weekday() in WEEKEND_NIGHTS else 100
        room = base * band_pct / 100 * weekend / 100 * season_pct(d, ctx.seasons) / 100
        extras = (
            occ.extra_adults * caps.extra_adult_price
            + occ.extra_child_beds * caps.extra_bed_price
            + occ.child_charge_per_night
        )
        meals = plan.meal_price_per_person * occ.persons_eating
        total = (room + extras + meals) * (100 - plan.discount_pct) / 100
        out.append((d, round_rupee(total)))
    return out


# --------------------------------------------------------------------------- tax, add-ons, totals


def gst_rate_pct(nightly_tariff: int, slabs: list[dict[str, Any]]) -> int:
    for slab in slabs:
        cap = slab.get("max_tariff")
        if cap is None or nightly_tariff <= cap:
            return int(slab["rate_pct"])
    return int(slabs[-1]["rate_pct"]) if slabs else 0


def addon_amount(unit: str, price: int, quantity: int, nights: int, persons: int) -> int:
    multiplier = {
        "per_stay": 1,
        "per_night": nights,
        "per_person": persons,
        "per_person_night": persons * nights,
    }[unit]
    return price * quantity * multiplier


def coupon_discount(
    subtotal: int, discount_type: str, value: int, max_discount: int | None, min_amount: int
) -> int:
    if subtotal < min_amount:
        return 0
    amount = value if discount_type == "flat" else subtotal * value // 100
    if max_discount is not None:
        amount = min(amount, max_discount)
    return round_rupee(min(amount, subtotal))


@dataclass
class RoomLine:
    nights: list[tuple[date, int]]
    tax_pct_by_night: list[int]

    @property
    def subtotal(self) -> int:
        return sum(p for _, p in self.nights)

    @property
    def tax(self) -> int:
        return sum(
            p * pct // 100 for (_, p), pct in zip(self.nights, self.tax_pct_by_night, strict=True)
        )


def room_line(nights: list[tuple[date, int]], slabs: list[dict[str, Any]]) -> RoomLine:
    return RoomLine(nights=nights, tax_pct_by_night=[gst_rate_pct(p, slabs) for _, p in nights])


@dataclass
class Totals:
    room_subtotal: int
    addons_subtotal: int
    subtotal: int
    discount: int
    tax: int
    total: int


def totals(rooms: list[RoomLine], addons_total: int, addon_gst_pct: int, discount: int) -> Totals:
    room_sub = sum(r.subtotal for r in rooms)
    room_tax = sum(r.tax for r in rooms)
    addon_tax = addons_total * addon_gst_pct // 100
    subtotal = room_sub + addons_total
    tax = room_tax + addon_tax
    if discount and subtotal:
        # GST is charged on the discounted value
        tax = tax * (subtotal - discount) // subtotal
    return Totals(
        room_subtotal=room_sub,
        addons_subtotal=addons_total,
        subtotal=subtotal,
        discount=discount,
        tax=tax,
        total=subtotal - discount + tax,
    )


def payable_now(total: int, option: str, part_pct: int) -> int:
    if option == "pay_at_hotel":
        return 0
    if option == "part":
        return round_rupee(total * part_pct / 100)
    return total


# --------------------------------------------------------------------------- cancellation


def free_cancellation_until(
    check_in: date, check_in_time: time, rules: list[dict[str, Any]], tz_offset_minutes: int = 330
) -> datetime | None:
    """Latest moment (UTC) a full refund is still possible, or None if never."""
    full = [r for r in rules if r.get("refund_pct") == 100 and r.get("hours_before", 0) > 0]
    if not full:
        return None
    hours = max(int(r["hours_before"]) for r in full)
    local = datetime.combine(check_in, check_in_time)
    utc = local - timedelta(minutes=tz_offset_minutes)
    return (utc - timedelta(hours=hours)).replace(tzinfo=UTC)


def refund_amount(
    *,
    amount_paid: int,
    total: int,
    first_night: int,
    hours_before_check_in: float,
    rules: list[dict[str, Any]],
) -> tuple[int, dict[str, Any] | None]:
    """Refund for a guest cancellation. Rules are checked from the largest hours_before down."""
    for rule in sorted(rules, key=lambda r: r.get("hours_before", 0), reverse=True):
        if hours_before_check_in >= rule.get("hours_before", 0):
            if "charge_nights" in rule:
                charge = min(total, first_night * int(rule["charge_nights"]))
                return max(0, amount_paid - charge), rule
            pct = int(rule.get("refund_pct", 0))
            return amount_paid * pct // 100, rule
    return 0, None


# --------------------------------------------------------------------------- room combinations


@dataclass(frozen=True)
class RoomOption:
    key: str
    caps: RoomCaps
    available: int
    nightly_price: int  # representative price for ranking


def _distribute(
    adults: int, kids: list[int], rooms: list[RoomOption], rules: list[ChildRule]
) -> list[Party] | None:
    """Greedy split of a party across rooms (largest rooms first). None if impossible."""
    if adults < len(rooms):
        return None
    order = sorted(range(len(rooms)), key=lambda i: -rooms[i].caps.max_occupancy)
    parties: list[list[Any]] = [[1, []] for _ in rooms]  # one adult each first
    remaining_adults = adults - len(rooms)
    for i in order:
        cap = rooms[i].caps.max_adults + rooms[i].caps.extra_beds_allowed - 1
        take = min(cap, remaining_adults)
        parties[i][0] += take
        remaining_adults -= take
    if remaining_adults:
        return None
    for age in sorted(kids, reverse=True):
        placed = False
        for i in order:
            trial = Party(parties[i][0], (*parties[i][1], age))
            if occupancy_for(rooms[i].caps, trial, rules).fits:
                parties[i][1].append(age)
                placed = True
                break
        if not placed:
            return None
    result = [Party(a, tuple(k)) for a, k in parties]
    if not all(occupancy_for(r.caps, p, rules).fits for r, p in zip(rooms, result, strict=True)):
        return None
    return result


def suggest_combinations(
    adults: int,
    children_ages: list[int],
    options: list[RoomOption],
    rules: list[ChildRule],
    max_rooms: int = 4,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Cheapest valid ways to fit a whole party into available rooms."""
    found: list[dict[str, Any]] = []
    for n in range(1, max_rooms + 1):
        for combo in itertools.combinations_with_replacement(options, n):
            counts: dict[str, int] = {}
            for o in combo:
                counts[o.key] = counts.get(o.key, 0) + 1
            if any(counts[o.key] > o.available for o in combo):
                continue
            parties = _distribute(adults, children_ages, list(combo), rules)
            if parties is None:
                continue
            found.append(
                {
                    "rooms": [
                        {"key": o.key, "adults": p.adults, "children_ages": list(p.children_ages)}
                        for o, p in zip(combo, parties, strict=True)
                    ],
                    "nightly_total": sum(o.nightly_price for o in combo),
                }
            )
        if len(found) >= limit:
            break
    found.sort(key=lambda c: (c["nightly_total"], len(c["rooms"])))
    return found[:limit]
