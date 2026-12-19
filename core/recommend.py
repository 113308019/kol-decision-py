"""推薦組合：在預算內挑出 CP 值最高的 KOL。"""
from .scoring import evaluate


def objective(e, goal):
    if goal == "exposure":
        return e["p"]["imp"]
    if goal == "engage":
        return e["p"]["eng"]
    return e["p"]["conv"]


def recommend(kols, brief, calib):
    """回傳 picked（推薦名單）、left（剩餘預算）、all（全部評估）、risky_out（被排除的高風險）。"""
    all_e = [evaluate(k, brief, calib) for k in kols if k["platform"] in brief["platforms"]]
    pool = [e for e in all_e
            if e["f"]["cat"] > 0 and e["k"]["price"] <= brief["budget"]
            and not (brief["exclude_high"] and e["m"]["level"] == "high")]
    for e in pool:
        e["value"] = objective(e, brief["goal"]) / max(1, e["k"]["price"]) * (e["total"] / 100)
    pool.sort(key=lambda e: -e["value"])

    left = brief["budget"]
    picked = []
    for e in pool:
        if len(picked) >= brief["max_kol"]:
            break
        if e["k"]["price"] <= left and e["total"] >= 35:
            picked.append(e)
            left -= e["k"]["price"]
    picked.sort(key=lambda e: -e["total"])

    risky_out = [e for e in all_e if e["f"]["cat"] > 0 and e["m"]["level"] == "high"] if brief["exclude_high"] else []
    return {"picked": picked, "left": left, "all": all_e, "risky_out": risky_out}


def only_selected(result, excluded, budget):
    """使用者在推薦名單取消勾選的人不加入專案。只從推薦名單裡刪人、不加人，所以一定在預算內。
    回傳只含勾選者的結果，剩餘預算重算。"""
    picked = [e for e in result["picked"] if e["k"]["id"] not in excluded]
    return {**result, "picked": picked, "left": budget - sum(e["k"]["price"] for e in picked)}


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
