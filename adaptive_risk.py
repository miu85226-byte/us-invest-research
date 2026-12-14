"""Experimental paper-only risk overlay. Not wired to live or baseline ledgers.
Requires externally verified, timestamped event assessments and market confirmation.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite

LIMITS = {"S": 0.65, "B": 0.40, "G": 0.25}
EQUITY = frozenset("VOO VXUS QQQ XLK SMH IWM XLF XLE XLI XLY XLV".split())

def decide(model, base, events, asof, market_confirmed):
    """Return candidate weights; never execute orders. Unknown data blocks action."""
    if model not in LIMITS:
        raise ValueError("Unsupported experimental model")
    if asof.tzinfo is None:
        raise ValueError("Timezone required")
    if any(not isfinite(v) or v < 0 for v in base.values()) or abs(sum(base.values())-1)>1e-8:
        raise ValueError("Invalid baseline")
    if market_confirmed is not True:
        return {"status":"unconfirmed", "weights":None, "events":[]}
    valid = {}
    for e in events:
        try:
            observed = datetime.fromisoformat(e["observed_utc"].replace("Z","+00:00"))
            published = datetime.fromisoformat(e["published_utc"].replace("Z","+00:00"))
            if observed.tzinfo is None or published.tzinfo is None:
                continue
            if not published <= observed <= asof or asof-published > timedelta(days=3):
                continue
            if e.get("verified") is not True or e.get("direction") != "adverse":
                continue
            severity = float(e["severity"])
            if not isfinite(severity) or not 0 <= severity <= 1:
                continue
            if not e["url"].startswith("https://") or not e["event_id"]:
                continue
            valid[e["event_id"]] = (severity, set(e["affected_assets"]) & EQUITY)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    weights = dict(base)
    moved = 0.0
    for asset in EQUITY & base.keys():
        severity = max((s for s, affected in valid.values() if asset in affected), default=0)
        reduction = base[asset]*severity*LIMITS[model]
        weights[asset] -= reduction
        moved += reduction
    if moved:
        weights["SGOV"] = weights.get("SGOV",0)+moved
    return {"status":"candidate_only", "weights":weights, "events":sorted(valid),
            "shift":moved, "warning":"Experimental thresholds; no execution or validated predictive edge."}
