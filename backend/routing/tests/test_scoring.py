import pytest

from routing.domain.risk import RiskLevel
from routing.domain.scoring import RankInput, deciding_criterion, rank, summarize

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def test_summary_miles_and_distance_weighted_average():
    s = summarize([L, H, S, L], [10, 20, 10, 60])
    assert s.miles_by_level[H] == 20
    assert s.severe_miles == 10
    assert s.average_risk == pytest.approx((2 * 20 + 3 * 10) / 100)
    assert s.max_level == S


def route(rid, levels, coverage, hours):
    return RankInput(rid, summarize(levels, coverage), hours * 3600)


def ids(items):
    return [i.route_id for i in items]


def test_fewest_severe_miles_wins_even_if_slower():
    fast = route("fast", [S, L], [10, 90], 10)
    slow = route("slow", [H, L], [50, 50], 14)
    assert ids(rank([fast, slow])) == ["slow", "fast"]
    assert deciding_criterion(slow, fast) == "fewer Severe miles"


def test_then_fewest_high_miles():
    a = route("a", [H, M], [30, 70], 10)
    b = route("b", [H, L], [10, 90], 12)
    assert ids(rank([a, b])) == ["b", "a"]
    assert deciding_criterion(b, a) == "fewer High miles"


def test_then_lowest_average_risk():
    a = route("a", [M, L], [80, 20], 10)
    b = route("b", [M, L], [20, 80], 11)
    assert ids(rank([a, b])) == ["b", "a"]
    assert deciding_criterion(b, a) == "lower average risk"


def test_then_shortest_time():
    a = route("a", [L], [100], 11)
    b = route("b", [L], [120], 10)
    assert ids(rank([a, b])) == ["b", "a"]
    assert deciding_criterion(b, a) == "shorter travel time"


def test_no_travel_is_worse_than_severe():
    nt = route("nt", [N, L], [5, 95], 9)
    sev = route("sev", [S, L], [30, 70], 9)
    assert ids(rank([nt, sev])) == ["sev", "nt"]
    assert deciding_criterion(sev, nt) == "fewer No Travel miles"
