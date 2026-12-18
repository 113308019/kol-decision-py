"""評分：基本指標、風險、契合度、預測成效、綜合分。"""
import math

from .constants import AGES, BENCH, GOALS, PARTS, PLAT_LABEL
from .utils import clamp, fmt, is_num, js_round, pct, split_tags


def num_str(x):
    """數字轉文字，整數不帶 .0（例如 34 而不是 34.0）。"""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


# ---------- 業配表現 ----------
# sp_ratio：業配影片觀看的中位數 ÷ 一般影片觀看的中位數（1 代表業配不掉量）
# sp_n：找到幾支業配影片；sp_share：業配影片占近期影片的比例
# 業配支數少時結果不穩，所以往 1 拉回（加 2 支「表現普通」的虛擬影片一起平均）
def sp_adj(k):
    n, r = k.get("sp_n") or 0, k.get("sp_ratio")
    return (n * r + 2) / (n + 2) if n > 0 and is_num(r) and r > 0 else 1


AUD_MIN = 28  # 跨類型路線要求的受眾契合（性別＋年齡，滿分 40）


def sp_ok(k):
    """至少 2 支業配、而且業配不太掉量，才算「證實很會業配」。支數少時 sp_adj 會往 1 拉回，所以不會被一兩支爆紅片騙到。"""
    return (k.get("sp_n") or 0) >= 2 and sp_adj(k) >= 0.85


def sp_text(k):
    r = k.get("sp_ratio")
    return f"{js_round(r * 100)}%（{num_str(k.get('sp_n') or 0)} 支業配）" if is_num(r) else "沒有資料"


def bench_of(k):
    return BENCH.get(k.get("platform"), BENCH["IG"])


def er_of(k):
    """互動率。YouTube 用（讚＋留言）÷ 平均觀看：訂閱的人不會每支影片都看，用訂閱數當分母會把大頻道都算成低互動。
    其他平台用（讚＋留言）÷ 粉絲數。"""
    eng = k["avg_likes"] + k["avg_comments"]
    if k.get("platform") == "YouTube":
        return eng / k["avg_views"] if k["avg_views"] > 0 else 0
    return eng / k["followers"] if k["followers"] > 0 else 0


def metrics(k):
    """互動率、觸及率、CPM、留言按讚比，以及風險檢查。"""
    b = bench_of(k)
    followers, views = k["followers"], k["avg_views"]
    likes, comments = k["avg_likes"], k["avg_comments"]
    er = er_of(k)
    reach = views / followers if followers > 0 else 0
    cpm = k["price"] / views * 1000 if views > 0 else math.inf
    cl = comments / likes if likes > 0 else 0

    flags = []
    if er < b["er"] * 0.25:
        flags.append({"p": 35, "t": f"互動率只有平台水準的 {js_round(er / b['er'] * 100)}%，可能有大量不活躍或假粉絲"})
    if er > b["er"] * 4:
        flags.append({"p": 20, "t": f"互動率是平台水準的 {er / b['er']:.1f} 倍，建議檢查是否有刷互動"})
    if k["growth_30d"] > 25 and er < b["er"] * 0.6:
        flags.append({"p": 30, "t": f"近 30 天粉絲成長 {num_str(k['growth_30d'])}%，但互動沒有跟上"})
    if likes > 0 and cl < 0.005:
        flags.append({"p": 20, "t": "留言數不到按讚數的 0.5%，按讚可能來自機器帳號"})
    if k["posts_30d"] < 2:
        flags.append({"p": 15, "t": f"近 30 天只發了 {num_str(k['posts_30d'])} 篇，帳號不太活躍"})

    risk = min(100, sum(f["p"] for f in flags))
    level = "high" if risk >= 45 else "mid" if risk >= 20 else "low"
    return {"er": er, "reach": reach, "cpm": cpm, "cl": cl, "flags": flags, "risk": risk, "level": level}


def term_hit(term, q):
    """標籤 term 是否符合關鍵字 q（互相包含，且長度夠接近）。"""
    return q in term or (len(term) >= 2 and term in q and len(term) / len(q) >= 0.6)


def fit_of(k, brief):
    """契合度 0–100 = 關鍵字（最高 60）+ 性別（最高 20）+ 年齡（最高 20）。"""
    kws = split_tags(brief.get("keywords", ""))
    terms = [str(x).lower() for x in [*(k.get("tags") or []), k.get("category") or "", k.get("name") or ""] if str(x)]
    matched = [w for w in kws if any(term_hit(t, w.lower()) for t in terms)]
    if kws:
        cat = js_round(60 * (0.5 + 0.5 * len(matched) / len(kws))) if matched else 0
    else:
        cat = 40
    g = 20
    if brief.get("gender") == "female":
        g = 20 * max(0, 1 - abs(80 - k["female_pct"]) / 60)
    if brief.get("gender") == "male":
        g = 20 * max(0, 1 - abs(20 - k["female_pct"]) / 60)

    a = 20
    if brief.get("age") != "all":
        i = AGES.index(brief["age"]) if brief.get("age") in AGES else -1
        j = AGES.index(k["main_age"]) if k.get("main_age") in AGES else -1
        a = 20 if i == j else (10 if j >= 0 and abs(i - j) == 1 else 0)

    # 受眾契合路線：關鍵字不符，但業配表現證實能把各種產品拍好，而且受眾性別＋年齡契合至少 70%（28/40）
    # → 關鍵字項給基本分 30，不直接排除
    cross = False
    if kws and not matched and sp_ok(k) and g + a >= AUD_MIN:
        cat, cross = 30, True

    return {"total": js_round(cat + g + a), "cat": cat, "g": g, "a": a, "matched": matched, "kw_count": len(kws), "cross": cross}


def predict(k, brief, fit, calib):
    """預測曝光、點擊、轉換、營收、ROI。calib 是各平台的校正係數。"""
    c = calib.get(k["platform"]) or {"views": 1, "ctr": 1, "cvr": 1}
    b = bench_of(k)
    base = {"imp": k["avg_views"] * sp_adj(k), "ctr": b["ctr"] * (0.5 + fit / 100), "cvr": brief["cvr"] / 100}
    imp = base["imp"] * c["views"]
    clicks = imp * base["ctr"] * c["ctr"]
    conv = clicks * base["cvr"] * c["cvr"]
    revenue = conv * brief["aov"]
    roi = (revenue - k["price"]) / k["price"] if k["price"] > 0 else 0
    eng = (k["avg_likes"] + k["avg_comments"]) * c["views"]
    return {"base": base, "imp": imp, "clicks": clicks, "conv": conv, "revenue": revenue, "roi": roi, "eng": eng}


def evaluate(k, brief, calib):
    """一位 KOL 的完整評估：四面向分數、權重、風險扣分、綜合分、預測。"""
    m = metrics(k)
    b = bench_of(k)
    f = fit_of(k, brief)
    if m["cpm"] == 0:
        cost = 100
    elif is_num(m["cpm"]):
        cost = clamp(50 * b["cpm"] / m["cpm"])
    else:
        cost = 0
    s = {"fit": f["total"], "er": clamp(50 * m["er"] / b["er"]), "reach": clamp(50 * m["reach"] / b["reach"]), "cost": cost}
    if m["er"] > b["er"] * 4:
        s["er"] = min(s["er"], 70)

    w = GOALS[brief["goal"]]["w"]
    parts = {key: w[key] * s[key] for key in PARTS}
    total_sum = sum(parts.values())
    penalty = min(total_sum, m["risk"] * 0.5)
    total = max(0, total_sum - penalty)
    return {"k": k, "m": m, "f": f, "s": s, "w": w, "parts": parts, "sum": total_sum, "penalty": penalty,
            "total": total, "p": predict(k, brief, f["total"], calib)}


def reasons(e, brief):
    """推薦理由（最多 3 條）和注意事項（最多 2 條）。"""
    good, bad = [], []
    b = bench_of(e["k"])
    f, m, k = e["f"], e["m"], e["k"]
    if f["matched"]:
        extra = f"（{len(f['matched'])}/{f['kw_count']}）" if len(f["matched"]) < f["kw_count"] else ""
        good.append(f"內容標籤符合需求：{'、'.join(f['matched'])}{extra}")
    if f.get("cross"):
        good.append("跨類型創作者：內容主題跟需求不同，但業配表現好，改用受眾契合判斷")
    sn, sa = k.get("sp_n") or 0, sp_adj(k)
    if sn >= 2 and sa >= 0.9:
        good.append(f"業配影片觀看約是一般影片的 {js_round(k['sp_ratio'] * 100)}%（{num_str(sn)} 支業配），觀眾不排斥業配")
    erx = m["er"] / b["er"]
    if erx >= 1.2:
        good.append(f"互動率 {pct(m['er'])}，是 {PLAT_LABEL.get(k['platform'], k['platform'])} 平均的 {erx:.1f} 倍")
    if m["reach"] / b["reach"] >= 1.2:
        good.append(f"平均觀看達粉絲數的 {pct(m['reach'], 0)}")
    if is_num(m["cpm"]) and m["cpm"] < b["cpm"] * 0.85:
        good.append(f"每千次觀看 NT${fmt(m['cpm'])}，低於平台基準 NT${b['cpm']}")
    if brief.get("gender") != "all" and f["g"] >= 16:
        good.append(f"受眾性別接近目標（女性約 {num_str(k['female_pct'])}%）")
    if sn >= 2 and sa < 0.75:
        bad.append(f"業配影片觀看只有一般影片的 {js_round(k['sp_ratio'] * 100)}%，業配容易掉量")
    for fl in m["flags"]:
        bad.append(fl["t"])
    if is_num(m["cpm"]) and m["cpm"] > b["cpm"] * 1.5:
        bad.append(f"報價偏高：每千次觀看 NT${fmt(m['cpm'])}")
    return {"good": good[:3], "bad": bad[:2]}


def partner_of(k, kols):
    """同一位創作者在另一個平台的帳號（YouTube ↔ IG）。"""
    if k["platform"] == "YouTube" and k.get("ig"):
        return next((x for x in kols if x["platform"] == "IG" and str(x.get("handle", "")).lower() == k["ig"]), None)
    if k["platform"] == "IG":
        h = str(k.get("handle", "")).lower()
        return next((x for x in kols if x["platform"] == "YouTube" and x.get("ig") == h), None)
    return None
