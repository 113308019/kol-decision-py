"""推薦組合：在預算內挑出 CP 值最高的 KOL。"""
from .scoring import evaluate


def objective(e, goal):
    if goal == "exposure":
        return e["p"]["imp"]
    if goal == "engage":
        return e["p"]["eng"]
    return e["p"]["conv"]


def _fill(pool, picked, left, max_kol, skip=()):
    """貪婪法：依 CP 值順序，把付得起、綜合分至少 35 的人加進名單，直到名額或預算用完。"""
    have = {e["k"]["id"] for e in picked} | set(skip)
    added = []
    for e in pool:
        if len(picked) + len(added) >= max_kol:
            break
        if e["k"]["id"] in have:
            continue
        if e["k"]["price"] <= left and e["total"] >= 35:
            added.append(e)
            left -= e["k"]["price"]
    return added, left


def recommend(kols, brief, calib, exclude=()):
    """回傳 picked（推薦名單）、left（剩餘預算）、all（全部評估）、risky_out（被排除的高風險）、
    removed（使用者從名單移除的人）。
    exclude 是使用者取消勾選的 KOL id：原本名單裡其他人保留不動，空出來的名額和預算
    照同樣規則由下一位遞補（e["refill"] = True）；遞補的人一樣要付得起，預算不夠就不補。"""
    exclude = set(exclude)
    all_e = [evaluate(k, brief, calib) for k in kols if k["platform"] in brief["platforms"]]
    removed = [e for e in all_e if e["k"]["id"] in exclude]
    pool = [e for e in all_e
            if e["f"]["cat"] > 0 and e["k"]["price"] <= brief["budget"]
            and not (brief["exclude_high"] and e["m"]["level"] == "high")]
    for e in pool:
        e["value"] = objective(e, brief["goal"]) / max(1, e["k"]["price"]) * (e["total"] / 100)
        e["refill"] = False
    pool.sort(key=lambda e: -e["value"])

    picked, left = _fill(pool, [], brief["budget"], brief["max_kol"])
    if exclude:
        kept = [e for e in picked if e["k"]["id"] not in exclude]
        left = brief["budget"] - sum(e["k"]["price"] for e in kept)
        added, left = _fill(pool, kept, left, brief["max_kol"], skip=exclude)
        for e in added:
            e["refill"] = True
        picked = kept + added
    picked.sort(key=lambda e: -e["total"])

    risky_out = [e for e in all_e if e["f"]["cat"] > 0 and e["m"]["level"] == "high"] if brief["exclude_high"] else []
    return {"picked": picked, "left": left, "all": all_e, "risky_out": risky_out, "removed": removed}


def totals(picked):
    t = {"cost": 0, "imp": 0, "clicks": 0, "conv": 0, "rev": 0}
    for e in picked:
        t["cost"] += e["k"]["price"]
        t["imp"] += e["p"]["imp"]
        t["clicks"] += e["p"]["clicks"]
        t["conv"] += e["p"]["conv"]
        t["rev"] += e["p"]["revenue"]
    t["roi"] = (t["rev"] - t["cost"]) / t["cost"] if t["cost"] > 0 else 0
    return t
