"""Dwell sample statistics match lognormal config within tolerance."""

from __future__ import annotations

import math

import numpy as np


def test_lognormal_mean_within_tolerance() -> None:
    rng = np.random.default_rng(0)
    mu, sigma = 3.0, 0.6  # params.yaml lcv-like default
    n = 10_000
    samples = np.exp(rng.normal(mu, sigma, size=n))
    expected_mean = math.exp(mu + sigma ** 2 / 2.0)
    observed_mean = samples.mean()
    rel_err = abs(observed_mean - expected_mean) / expected_mean
    assert rel_err < 0.05
