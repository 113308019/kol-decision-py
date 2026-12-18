"""結案回填與模型校正。"""
import copy
import math

from .constants import DEFAULT_BRIEF, PLATFORMS
from .recommend import recommend
from .scoring import evaluate
from .utils import js_round, today, uid


def fresh_calib():
    return {p: {"views": 1, "ctr": 1, "cvr": 1} for p in PLATFORMS}


def fresh_history():
    return [{"v": 1, "date": today(), "note": "初始模型（未校正）", "calib": fresh_calib()}]


def error_ratio(pred, act):
    """（實際 − 預測）÷ 預測；預測不是正數時回傳 None。"""
    if not (isinstance(pred, (int, float)) and pred > 0) or act is None:
        return None
    return (act - pred) / pred


def _geo_mean(values):
    v = [x for x in values if x is not None and math.isfinite(x) and x > 0]
    if not v:
        return None
    return math.exp(sum(math.log(x) for x in v) / len(v))


def calib_targets(campaigns):
    """每個平台「實際 ÷ 預測」的幾何平均，當作校正目標。"""
    t = {}
    for p in PLATFORMS:
        rs = [c for c in campaigns if c["platform"] == p and c.get("actual")]
        views = _geo_mean([c["actual"]["imp"] / c["base"]["imp"] if c["base"]["imp"] else None for c in rs])
        ctr = _geo_mean([(c["actual"]["clicks"] / c["actual"]["imp"]) / c["base"]["ctr"]
                         if c["actual"]["imp"] > 0 and c["base"]["ctr"] else None for c in rs])
        cvr = _geo_mean([(c["actual"]["conv"] / c["actual"]["clicks"]) / c["base"]["cvr"]
                         if c["actual"]["clicks"] > 0 and c["base"]["cvr"] else None for c in rs])
        t[p] = {"n": len(rs), "views": views, "ctr": ctr, "cvr": cvr}
    return t


def blended(old, target):
    """往目標修正一半（取幾何平均），避免被單一案例帶偏。"""
    return round(math.sqrt(old * target), 3) if target else old


def mape(filled, key):
    """平均絕對誤差。"""
    v = [abs(c["actual"][key] - c["pred"][key]) / c["pred"][key] for c in filled if c["pred"][key] > 0]
    return sum(v) / len(v) if v else None


def new_calibration(calib, campaigns):
    t = calib_targets(campaigns)
    return {p: {k: blended(calib[p][k], t[p][k]) for k in ("views", "ctr", "cvr")} for p in PLATFORMS}


def apply_calibration(model, campaigns):
    filled = [c for c in campaigns if c.get("actual")]
    nc = new_calibration(model["calib"], campaigns)
    model["calib"] = nc
    model["calib_history"].append({"v": len(model["calib_history"]) + 1, "date": today(),
                                   "note": f"依 {len(filled)} 筆結案資料校正", "calib": copy.deepcopy(nc)})
    return len(model["calib_history"])


def make_campaign_rows(name, picked, brief):
    """把推薦組合存成專案（每位 KOL 一筆）。"""
    cid = uid()
    rows = []
    for e in picked:
        rows.append({
            "id": uid(), "cid": cid, "campaign": name, "date": today(), "kol_id": e["k"]["id"],
            "kol_name": e["k"]["name"], "platform": e["k"]["platform"], "cost": e["k"]["price"], "aov": brief["aov"],
            "base": dict(e["p"]["base"]),
            "pred": {"imp": e["p"]["imp"], "clicks": e["p"]["clicks"], "conv": e["p"]["conv"], "revenue": e["p"]["revenue"]},
            "actual": None,
        })
    return rows


def demo_campaigns(kols, calib, brief=None):
    """範例結案資料（跟網頁版相同的 5 筆）。
    名單裡沒有內建範例 KOL 時（例如只匯入真實資料），改用目前需求推薦出來的前 5 位，實際成效是模擬的。"""
    br = dict(DEFAULT_BRIEF)
    cid = uid()
    mult = [(0.72, 1.3, 1.1), (1.15, 0.9, 1.2), (0.95, 1.4, 0.8), (1.05, 0.7, 0.9), (None, None, None)]
    ids = ["s18", "s1", "s13", "s27", "s3"]
    picks = [next((x for x in kols if x["id"] == kid), None) for kid in ids]
    name = "範例｜美妝新品上市 "
    if not any(picks):
        br = dict(brief or DEFAULT_BRIEF)
        picks = [e["k"] for e in recommend(kols, br, calib)["picked"][:5]]
        name = "模擬結案（實際成效為虛構）"
    rows = []
    for k, (fv, fc, fr) in zip(picks, mult):
        if not k:
            continue
        e = evaluate(k, br, calib)
        rec = {"id": uid(), "cid": cid, "campaign": name + today(), "date": today(), "kol_id": k["id"],
               "kol_name": k["name"], "platform": k["platform"], "cost": k["price"], "aov": br["aov"],
               "base": dict(e["p"]["base"]),
               "pred": {"imp": e["p"]["imp"], "clicks": e["p"]["clicks"], "conv": e["p"]["conv"], "revenue": e["p"]["revenue"]},
               "actual": None}
        if fv:
            imp = js_round(e["p"]["imp"] * fv)
            clicks = js_round(e["p"]["clicks"] * fv * fc)
            conv = js_round(e["p"]["conv"] * fv * fc * fr)
            rec["actual"] = {"imp": imp, "clicks": clicks, "conv": conv, "revenue": conv * br["aov"]}
        rows.append(rec)
    return rows
