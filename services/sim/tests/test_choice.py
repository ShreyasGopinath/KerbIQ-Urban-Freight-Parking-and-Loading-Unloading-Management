"""MNL parking choice: probabilities valid, respond to price and fine."""

from __future__ import annotations

from kerbiq.engine.choice import choose
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def _setup():
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    for v in make_vehicles(1):
        state.vehicles[v.id] = v
    return params, state


def test_probs_sum_to_one() -> None:
    params, state = _setup()
    v = state.vehicles[0]
    policy = P0Baseline()
    _alt, probs = choose(
        v, 50.0, 1.5, state, params.choice, params.enforcement,
        0.35, policy.admission, policy.price,
    )
    assert abs(probs.sum() - 1.0) < 1e-9
    assert (probs >= 0).all()


def test_fine_lowers_double_park_prob() -> None:
    params, state = _setup()
    v = state.vehicles[0]
    policy = P0Baseline()
    _alt, p_low = choose(
        v, 50.0, 1.5, state, params.choice, params.enforcement,
        0.35, policy.admission, policy.price,
    )
    # With large fine, enforcement.fine_amount_inr → 10000
    params2 = params.model_copy(update={
        "enforcement": params.enforcement.model_copy(update={"fine_amount_inr": 100000.0,
                                                              "fine_probability_per_min": 0.9})
    })
    # Reset rng to same state
    state2 = make_state(make_graph(), seed=1)
    for vv in make_vehicles(1):
        state2.vehicles[vv.id] = vv
    v2 = state2.vehicles[0]
    _alt2, p_high = choose(
        v2, 50.0, 1.5, state2, params2.choice, params2.enforcement,
        0.35, policy.admission, policy.price,
    )
    # Double-park is the 3rd-to-last alternative (bays + cruise + double + footpath)
    # Index of double alternative = len - 2
    dp_idx = len(p_low) - 2
    assert p_high[dp_idx] < p_low[dp_idx]


def test_price_lowers_legal_bay_prob() -> None:
    params, state = _setup()
    v = state.vehicles[0]

    class FreePolicy(P0Baseline):
        def price(self, bay_id, t, state):  # noqa: ARG002
            return 0.0

    class PricedPolicy(P0Baseline):
        def price(self, bay_id, t, state):  # noqa: ARG002
            return 1000.0

    _a, p_free = choose(
        v, 50.0, 1.5, state, params.choice, params.enforcement,
        0.35, FreePolicy().admission, FreePolicy().price,
    )
    state2 = make_state(make_graph(), seed=1)
    for vv in make_vehicles(1):
        state2.vehicles[vv.id] = vv
    v2 = state2.vehicles[0]
    _b, p_priced = choose(
        v2, 50.0, 1.5, state2, params.choice, params.enforcement,
        0.35, PricedPolicy().admission, PricedPolicy().price,
    )
    # Sum of first N (legal bay) alternatives should drop under high price
    # The structure is [bays...] + [cruise, double, footpath]
    n_free = len(p_free) - 3
    n_priced = len(p_priced) - 3
    if n_free > 0 and n_priced > 0:
        assert p_priced[:n_priced].sum() <= p_free[:n_free].sum()


def test_legal_probability_invariant_to_bay_segmentation() -> None:
    """Regression (2026-12-01): duplicating bays must not raise P(legal).

    Under plain MNL every bay was its own alternative, so splitting the same
    kerb into more segments mechanically increased legal parking.
    """
    from kerbiq.engine.state import BayState

    params, state = _setup()
    v = state.vehicles[0]
    policy = P0Baseline()
    _a, p_base = choose(v, 50.0, 1.5, state, params.choice, params.enforcement,
                        0.35, policy.admission, policy.price)

    _params2, state2 = _setup()
    for i in range(20):  # 20 identical copies of bay b1
        b = state2.bays["b1"]
        bid = f"b1_copy{i}"
        state2.bays[bid] = BayState(
            bay_id=bid, edge_u=b.edge_u, edge_v=b.edge_v, edge_key=b.edge_key, side=b.side,
            length_m=b.length_m, legal_flag=1, allowed_classes=list(b.allowed_classes),
            centroid_x=b.centroid_x, centroid_y=b.centroid_y, price_per_hour=0.0,
            capacity_by_class=dict(b.capacity_by_class),
        )
        state2.bay_coords.append((bid, (1, 2, 0), b.centroid_x, b.centroid_y))
    _b, p_many = choose(state2.vehicles[0], 50.0, 1.5, state2, params.choice,
                        params.enforcement, 0.35, policy.admission, policy.price)
    assert len(p_base) == len(p_many) == 4  # best legal + cruise + double + footpath
    assert abs(p_base[0] - p_many[0]) < 1e-12
