from datetime import date, timedelta

from app.models import HotelDeal
from app.services.deals import best_deal, describe
from app.services.risk import assess

TODAY = date(2026, 12, 4)


def _deal(pct: int, **kw: object) -> HotelDeal:
    return HotelDeal(name=f"{pct}%", discount_pct=pct, is_active=True, **kw)


def test_best_deal_picks_the_biggest_one_that_applies() -> None:
    early = _deal(15, min_days_ahead=30)
    last_minute = _deal(10, max_days_ahead=3)
    long_stay = _deal(20, min_nights=5)
    window = _deal(25, stay_from=date(2026, 12, 20), stay_to=date(2026, 12, 31))
    deals = [early, last_minute, long_stay, window]

    def best(ci: date, nights: int) -> HotelDeal | None:
        return best_deal(deals, ci, ci + timedelta(days=nights), TODAY)

    assert best(TODAY + timedelta(days=2), 1) is last_minute
    assert best(TODAY + timedelta(days=45), 2) is early
    assert best(TODAY + timedelta(days=45), 6) is long_stay  # 20% beats 15%
    assert best(date(2026, 12, 24), 6) is window
    assert best(TODAY + timedelta(days=10), 2) is None
    early.is_active = False
    assert best(TODAY + timedelta(days=45), 2) is None


def test_describe_reads_like_a_sentence() -> None:
    assert describe(_deal(15, min_days_ahead=30)) == "15% off when you book 30+ days ahead"
    assert (
        describe(_deal(10, max_days_ahead=3, min_nights=2))
        == "10% off when you check in within 3 days, stay 2+ nights"
    )
    assert describe(_deal(5)) == "5% off"


def test_risk_levels() -> None:
    assert assess(0, 0, 4)["level"] == "low"
    assert assess(1, 0, 4)["level"] == "medium"
    assert assess(2, 0, 9)["level"] == "high"
    flagged = assess(0, 3, 1)
    assert flagged["level"] == "medium" and flagged["reasons"] == ["3 cancellations vs 1 stays"]
    assert assess(0, 3, 5)["level"] == "low"  # mostly stays: cancellations are normal
