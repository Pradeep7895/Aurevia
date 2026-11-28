from datetime import date, time
from typing import Any

import pytest

from app.services import pricing as p

RULES = [
    p.ChildRule(0, 5, "free"),
    p.ChildRule(6, 11, "child", 50000),
    p.ChildRule(12, 17, "adult"),
]
DELUXE = p.RoomCaps(
    max_adults=2,
    max_children=1,
    max_occupancy=3,
    extra_beds_allowed=1,
    base_price=300000,  # Rs 3,000
    extra_adult_price=80000,
    extra_bed_price=100000,
)
SLABS: list[dict[str, Any]] = [
    {"max_tariff": 750000, "rate_pct": 5},
    {"max_tariff": None, "rate_pct": 18},
]
MON, TUE, FRI = date(2030, 1, 7), date(2030, 1, 8), date(2030, 1, 11)


def occ(adults: int, *kids: int) -> p.Occupancy:
    return p.occupancy_for(DELUXE, p.Party(adults, tuple(kids)), RULES)


# ---------------------------------------------------------------- occupancy


@pytest.mark.parametrize(
    ("age", "kind"),
    [(0, "free"), (5, "free"), (6, "child"), (11, "child"), (12, "adult"), (17, "adult")],
)
def test_child_age_boundaries(age: int, kind: str) -> None:
    assert p.classify_child(age, RULES).charge_type == kind


def test_two_adults_fit_without_extras() -> None:
    o = occ(2)
    assert o.fits and o.extra_beds == 0 and o.persons_eating == 2


def test_free_infant_does_not_use_capacity() -> None:
    o = occ(2, 2, 4)  # two children under 6
    assert o.fits and o.extra_beds == 0 and o.free_children == 2 and o.persons_eating == 2


def test_third_adult_needs_extra_bed() -> None:
    o = occ(3)
    assert o.fits and o.extra_adults == 1


def test_teenager_counts_as_adult() -> None:
    o = occ(2, 13)
    assert o.effective_adults == 3 and o.extra_adults == 1


def test_too_many_guests_rejected() -> None:
    assert not occ(4).fits
    assert not occ(2, 8, 9, 10).fits


def test_child_charge_only_for_children_not_on_extra_bed() -> None:
    o = occ(2, 8, 9)  # max_children=1 -> one child on an extra bed
    assert o.fits
    assert o.extra_child_beds == 1
    assert o.child_charge_per_night == 50000


# ---------------------------------------------------------------- nightly prices


def test_weekday_base_price() -> None:
    prices = p.nightly_prices(DELUXE, p.PlanInfo(), 100, occ(2), MON, TUE, p.RateContext())
    assert prices == [(MON, 300000)]


def test_floor_band_and_weekend_multipliers() -> None:
    ctx = p.RateContext(weekend_pct=110)
    prices = p.nightly_prices(DELUXE, p.PlanInfo(), 120, occ(2), FRI, date(2030, 1, 13), ctx)
    # Friday and Saturday nights: 3000 x 1.2 x 1.1 = 3960
    assert [x for _, x in prices] == [396000, 396000]


def test_season_uses_highest_match_and_override_wins_base() -> None:
    ctx = p.RateContext(
        seasons=[p.Season(MON, MON, 130), p.Season(MON, TUE, 150)],
        overrides={TUE: p.Override(price=200000)},
    )
    prices = p.nightly_prices(DELUXE, p.PlanInfo(), 100, occ(2), MON, date(2030, 1, 9), ctx)
    assert prices == [(MON, 450000), (TUE, 300000)]  # 3000x1.5 ; override 2000x1.5


def test_meal_plan_extras_and_discount() -> None:
    plan = p.PlanInfo(meal_price_per_person=40000, discount_pct=10)
    prices = p.nightly_prices(DELUXE, plan, 100, occ(3), MON, TUE, p.RateContext())
    # (3000 + extra adult 800 + meals 3x400) x 0.9 = 4500
    assert prices == [(MON, 450000)]


def test_closed_dates_and_min_stay() -> None:
    ctx = p.RateContext(overrides={TUE: p.Override(closed=True)})
    assert "Not available" in (p.stay_restriction(MON, date(2030, 1, 9), ctx) or "")
    ctx = p.RateContext(overrides={MON: p.Override(min_stay=2)})
    assert "Minimum stay" in (p.stay_restriction(MON, TUE, ctx) or "")
    assert p.stay_restriction(MON, date(2030, 1, 9), ctx) is None


# ---------------------------------------------------------------- tax and totals


@pytest.mark.parametrize(("tariff", "rate"), [(750000, 5), (750100, 18), (100000, 5)])
def test_gst_slab_boundaries(tariff: int, rate: int) -> None:
    assert p.gst_rate_pct(tariff, SLABS) == rate


def test_totals_with_addons_and_coupon() -> None:
    line = p.room_line([(MON, 300000), (TUE, 800000)], SLABS)
    assert line.tax == 15000 + 144000
    t = p.totals([line], addons_total=100000, addon_gst_pct=18, discount=0)
    assert t.subtotal == 1200000
    assert t.tax == 159000 + 18000
    assert t.total == 1200000 + 177000
    discounted = p.totals([line], addons_total=100000, addon_gst_pct=18, discount=120000)
    assert discounted.tax == 177000 * 1080000 // 1200000  # GST on the discounted value
    assert discounted.total == 1200000 - 120000 + discounted.tax


def test_addon_units() -> None:
    assert p.addon_amount("per_stay", 1000, 1, 3, 2) == 1000
    assert p.addon_amount("per_night", 1000, 1, 3, 2) == 3000
    assert p.addon_amount("per_person", 1000, 2, 3, 2) == 4000
    assert p.addon_amount("per_person_night", 1000, 1, 3, 2) == 6000


def test_coupon_rules() -> None:
    assert p.coupon_discount(500000, "percent", 10, 30000, 0) == 30000  # capped
    assert p.coupon_discount(500000, "flat", 50000, None, 0) == 50000
    assert p.coupon_discount(100000, "flat", 50000, None, 200000) == 0  # below minimum


def test_payable_now() -> None:
    assert p.payable_now(1000000, "full", 25) == 1000000
    assert p.payable_now(1000000, "part", 25) == 250000
    assert p.payable_now(1000000, "pay_at_hotel", 25) == 0


# ---------------------------------------------------------------- cancellation


FLEX = [{"hours_before": 24, "refund_pct": 100}, {"hours_before": 0, "charge_nights": 1}]
MODERATE = [{"hours_before": 72, "refund_pct": 100}, {"hours_before": 0, "refund_pct": 50}]


@pytest.mark.parametrize(
    ("hours", "rules", "expected"),
    [
        (48, FLEX, 900000),  # full refund
        (24, FLEX, 900000),  # boundary is inclusive
        (10, FLEX, 600000),  # first night (3000) charged
        (100, MODERATE, 900000),
        (30, MODERATE, 450000),
        (5, [{"hours_before": 0, "refund_pct": 0}], 0),
        (-5, FLEX, 0),  # after check-in time: no rule matches
    ],
)
def test_refund_amounts(hours: float, rules: list[dict[str, int]], expected: int) -> None:
    amount, _ = p.refund_amount(
        amount_paid=900000,
        total=900000,
        first_night=300000,
        hours_before_check_in=hours,
        rules=rules,
    )
    assert amount == expected


def test_free_cancellation_deadline_in_utc() -> None:
    deadline = p.free_cancellation_until(date(2030, 1, 10), time(14, 0), FLEX)
    assert deadline is not None
    # 14:00 IST = 08:30 UTC, minus 24h
    assert deadline.isoformat() == "2030-01-09T08:30:00+00:00"
    assert (
        p.free_cancellation_until(
            date(2030, 1, 10), time(14), [{"hours_before": 0, "refund_pct": 0}]
        )
        is None
    )


# ---------------------------------------------------------------- combinations


def test_suggest_combinations_for_big_family() -> None:
    family = p.RoomCaps(4, 2, 5, 1, 520000)
    options = [p.RoomOption("deluxe", DELUXE, 5, 300000), p.RoomOption("family", family, 2, 520000)]
    combos = p.suggest_combinations(4, [4, 9], options, RULES)
    assert combos, "expected at least one way to fit the party"
    best = combos[0]
    assert best["nightly_total"] == 520000  # one family room beats two deluxe rooms
    assert sum(r["adults"] for r in best["rooms"]) == 4
    # every suggestion actually fits
    caps = {"deluxe": DELUXE, "family": family}
    for combo in combos:
        for r in combo["rooms"]:
            assert p.occupancy_for(
                caps[r["key"]], p.Party(r["adults"], tuple(r["children_ages"])), RULES
            ).fits


def test_suggest_respects_availability() -> None:
    options = [p.RoomOption("deluxe", DELUXE, 1, 300000)]
    assert p.suggest_combinations(4, [], options, RULES) == []
