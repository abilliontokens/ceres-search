"""Upper limits on the number of objects when nothing was found (preregistration.md section 9).

    N_max = 3.0 / recall_low

recall_low is the one-sided 95% Clopper-Pearson lower bound of the measured recall. The point value
3.0 / recall is given beside it. No limit is given ("not limited") where recall_low is under 0.1.
"""
from __future__ import annotations

from scipy.stats import beta

MIN_RECALL_LOW = 0.1


def recall_low(found: int, planted: int, conf: float = 0.95) -> float:
    """One-sided lower bound: the recall at which `found` or more of `planted` has probability 1 - conf."""
    if not 0 <= found <= planted or planted == 0:
        raise ValueError(f"found {found} of {planted}")
    return 0.0 if found == 0 else float(beta.ppf(1.0 - conf, found, planted - found + 1))


def limit(found: int, planted: int) -> dict:
    low = recall_low(found, planted)
    return {
        "found": found, "planted": planted, "recall": round(found / planted, 4), "recall_low95": round(low, 4),
        "n_max": round(3.0 / low, 2) if low >= MIN_RECALL_LOW else None,
        "n_max_point": round(3.0 * planted / found, 2) if found else None,
        "text": f"fewer than {3.0 / low:.1f}" if low >= MIN_RECALL_LOW else "not limited",
    }


def pooled_limits(rows: list[tuple[float, int, int]]) -> list[dict]:
    """rows = (size, found, planted) for one fake type -> one limit per minimum size, pooling that size and
    everything larger. All minimum sizes are reported, so none is picked after the fact."""
    rows = sorted(rows)
    return [{"min_size": s, **limit(sum(r[1] for r in rows[i:]), sum(r[2] for r in rows[i:]))}
            for i, (s, _, _) in enumerate(rows)]
