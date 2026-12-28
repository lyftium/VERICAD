"""Pure-Python 1D aerospace tolerance stack-up analyzer (WC, RSS, Bender, Cp/Cpk, Monte Carlo).

Zero external dependencies. Supports symmetric and asymmetric bilateral tolerances,
sensitivity decomposition (variance share %), process capability (Cp / Cpk), and
deterministic seeded Gaussian Monte Carlo simulation.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from typing import Any


def _as_finite_float(val: Any, name: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be finite.")
    return fval


def analyze_stackup_1d(
    contributors: Sequence[Mapping[str, Any]],
    *,
    spec_min: float | None = None,
    spec_max: float | None = None,
    sigma_level: float = 3.0,
    n_mc: int = 10_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Run a 1D tolerance stack-up across signed nominal/tolerance contributors."""
    if not contributors:
        raise ValueError("contributors must be non-empty.")
    if sigma_level <= 0.0 or not math.isfinite(sigma_level):
        raise ValueError("sigma_level must be > 0 and finite.")
    if n_mc < 1:
        raise ValueError("n_mc must be >= 1.")

    parsed: list[dict[str, Any]] = []
    mean_sum = 0.0
    wc_half = 0.0
    var_sum = 0.0

    for idx, raw in enumerate(contributors):
        name = str(raw.get("name") or f"dim_{idx + 1}").strip()
        sign = raw.get("sign")
        if sign not in (-1, 1) or isinstance(sign, bool):
            raise ValueError(f"contributors[{idx}].sign must be +1 or -1.")
        nom = _as_finite_float(raw.get("nominal", 0.0), f"contributors[{idx}].nominal")
        tp = _as_finite_float(raw.get("tol_plus", 0.0), f"contributors[{idx}].tol_plus")
        tm = _as_finite_float(raw.get("tol_minus", 0.0), f"contributors[{idx}].tol_minus")
        if tp < 0.0 or tm < 0.0:
            raise ValueError(f"contributors[{idx}] tolerances must be >= 0 (magnitudes).")
        # Asymmetric bilateral shift converts [nom - tm, nom + tp] -> center +/- half_tol
        center = nom + 0.5 * (tp - tm)
        half = 0.5 * (tp + tm)
        mean_sum += sign * center
        wc_half += half
        var_i = half * half
        var_sum += var_i
        parsed.append(
            {
                "name": name,
                "sign": int(sign),
                "nominal": nom,
                "tol_plus": tp,
                "tol_minus": tm,
                "centered_mean": round(center, 6),
                "half_tol": round(half, 6),
                "_var": var_i,
            }
        )

    rss_half = math.sqrt(var_sum)
    bender_half = 1.5 * rss_half
    wc_min = mean_sum - wc_half
    wc_max = mean_sum + wc_half
    rss_min = mean_sum - rss_half
    rss_max = mean_sum + rss_half

    sigma_assy = rss_half / sigma_level if rss_half > 0.0 else 0.0
    cp: float | None = None
    cpk: float | None = None
    wc_in_spec: bool | None = None
    rss_in_spec: bool | None = None
    if spec_min is not None and spec_max is not None:
        if spec_max <= spec_min:
            raise ValueError("spec_max must be > spec_min.")
        wc_in_spec = wc_min >= spec_min and wc_max <= spec_max
        rss_in_spec = rss_min >= spec_min and rss_max <= spec_max
        if sigma_assy > 0.0:
            cp = round((spec_max - spec_min) / (6.0 * sigma_assy), 4)
            cpk = round(min(spec_max - mean_sum, mean_sum - spec_min) / (3.0 * sigma_assy), 4)

    # Deterministic seeded Gaussian Monte Carlo
    rng = random.Random(seed)
    mc_sum = 0.0
    mc_sq = 0.0
    mc_lo = float("inf")
    mc_hi = float("-inf")
    oos = 0
    for _ in range(n_mc):
        gap = mean_sum + (rng.gauss(0.0, sigma_assy) if sigma_assy > 0.0 else 0.0)
        mc_sum += gap
        mc_sq += gap * gap
        if gap < mc_lo:
            mc_lo = gap
        if gap > mc_hi:
            mc_hi = gap
        if spec_min is not None and spec_max is not None and (gap < spec_min or gap > spec_max):
            oos += 1
    mc_mean = mc_sum / n_mc
    mc_var = max(0.0, (mc_sq / n_mc) - mc_mean * mc_mean)
    mc_std = math.sqrt(mc_var)
    mc_ppm = round((oos / n_mc) * 1_000_000.0, 1) if (spec_min is not None and spec_max is not None) else None

    sensitivity: list[dict[str, Any]] = []
    for item in parsed:
        share = (item["_var"] / var_sum * 100.0) if var_sum > 0.0 else 0.0
        sensitivity.append(
            {
                "name": item["name"],
                "sign": item["sign"],
                "nominal": item["nominal"],
                "tol_plus": item["tol_plus"],
                "tol_minus": item["tol_minus"],
                "half_tol": item["half_tol"],
                "variance_share_pct": round(share, 2),
            }
        )
    sensitivity.sort(key=lambda r: float(r["variance_share_pct"]), reverse=True)

    return {
        "schema": "vericad.stackup_1d.v1",
        "mean": round(mean_sum, 6),
        "wc_min": round(wc_min, 6),
        "wc_max": round(wc_max, 6),
        "wc_half_tol": round(wc_half, 6),
        "rss_min": round(rss_min, 6),
        "rss_max": round(rss_max, 6),
        "rss_half_tol": round(rss_half, 6),
        "bender_half_tol": round(bender_half, 6),
        "wc_in_spec": wc_in_spec,
        "rss_in_spec": rss_in_spec,
        "cp": cp,
        "cpk": cpk,
        "sigma_level": sigma_level,
        "monte_carlo": {
            "n_samples": n_mc,
            "seed": seed,
            "mean": round(mc_mean, 6),
            "std": round(mc_std, 6),
            "min": round(mc_lo, 6),
            "max": round(mc_hi, 6),
            "out_of_spec_ppm": mc_ppm,
        },
        "contributors": sensitivity,
        "human_verified": False,
        "recommendation_only": True,
    }
