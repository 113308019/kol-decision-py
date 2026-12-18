"""資料存取：KOL 名單、結案紀錄、模型設定，以及 CSV 匯入匯出、整包備份。

存檔位置（都在 data/ 資料夾）：
- kols.csv       目前的 KOL 名單
- campaigns.csv  結案回填紀錄
- model.json     合作條件、校正係數、模型版本、已刪除的 KOL、候選人資料庫新增的帳號
"""
import copy
import csv
import io
import json
import os
import time
from datetime import datetime

from .calibrate import fresh_calib, fresh_history
from .constants import AGES, CAT_TAGS, DEFAULT_BRIEF, FIELDS, sample_kols
from .utils import clamp, kol_key, split_tags, to_num, today, uid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
KOLS_PATH = os.path.join(DATA_DIR, "kols.csv")
CAMPS_PATH = os.path.join(DATA_DIR, "campaigns.csv")
MODEL_PATH = os.path.join(DATA_DIR, "model.json")

NUM_FIELDS = ["followers", "avg_views", "avg_likes", "avg_comments", "posts_30d", "growth_30d", "price", "female_pct"]
CAMP_COLS = ["id", "cid", "campaign", "date", "kol_id", "kol_name", "platform", "cost", "aov",
             "base_imp", "base_ctr", "base_cvr", "pred_imp", "pred_clicks", "pred_conv", "pred_revenue",
             "actual_imp", "actual_clicks", "actual_conv", "actual_revenue"]


def _clean_num(x):
    return int(x) if isinstance(x, float) and x.is_integer() else x


def _norm_sp(k):
    """業配表現欄位是選填：沒資料時 sp_ratio、sp_share 是 None，sp_n 是 0。"""
    blank = lambda v: v is None or str(v).strip() == ""
    k["sp_ratio"] = None if blank(k.get("sp_ratio")) else to_num(k["sp_ratio"], None)
    k["sp_share"] = None if blank(k.get("sp_share")) else to_num(k["sp_share"], None)
    k["sp_n"] = _clean_num(to_num(k.get("sp_n") or 0, 0))
    return k


def _norm_kol(k):
    """補齊欄位、把數字欄位轉成數字、標籤轉成清單。"""
    k = dict(k)
    for f in NUM_FIELDS:
        k[f] = _clean_num(to_num(k.get(f), 0))
    tags = split_tags(k.get("tags"))
    if not tags:
        cat = k.get("category") or ""
        tags = list(CAT_TAGS.get(cat, [cat] if cat else []))
    k["tags"] = tags
    k.setdefault("id", "i" + uid())
    k["ig"] = str(k.get("ig") or "").lstrip("@").lower()
    _norm_sp(k)
    for f in ("name", "handle", "platform", "category", "main_age", "source"):
        k[f] = str(k.get(f) or "")
    return k


class AppState:
    """整個系統的資料。GUI 改完資料後呼叫 save()。"""

    def __init__(self):
        self.kols = sample_kols()
        self.campaigns = []
        self.brief = copy.deepcopy(DEFAULT_BRIEF)
        self.calib = fresh_calib()
        self.calib_history = fresh_history()
        self.removed = []      # [{key, kol, date}]
        self.pool_extra = {}   # {分類: [帳號]}
        self.ts = 0            # 最後修改時間（毫秒），雲端同步用來判斷哪邊比較新

    # ---------- 讀檔 ----------
    def load(self):
        if os.path.exists(KOLS_PATH):
            with open(KOLS_PATH, encoding="utf-8-sig", newline="") as f:
                self.kols = [_norm_kol(r) for r in csv.DictReader(f)]
        if os.path.exists(CAMPS_PATH):
            with open(CAMPS_PATH, encoding="utf-8-sig", newline="") as f:
                self.campaigns = [self._camp_from_row(r) for r in csv.DictReader(f)]
        if os.path.exists(MODEL_PATH):
            with open(MODEL_PATH, encoding="utf-8") as f:
                m = json.load(f)
            self.brief = {**DEFAULT_BRIEF, **m.get("brief", {})}
            self.calib = {**fresh_calib(), **m.get("calib", {})}
            self.calib_history = m.get("calib_history") or fresh_history()
            self.removed = m.get("removed", [])
            self.pool_extra = m.get("pool_extra", {})
            self.ts = m.get("ts", 0)
        return self

    @staticmethod
    def _camp_from_row(r):
        n = lambda key: to_num(r.get(key), 0)
        actual = None
        if str(r.get("actual_imp", "")).strip() != "":
            actual = {"imp": n("actual_imp"), "clicks": n("actual_clicks"), "conv": n("actual_conv"), "revenue": n("actual_revenue")}
        return {"id": r["id"], "cid": r["cid"], "campaign": r["campaign"], "date": r["date"], "kol_id": r["kol_id"],
                "kol_name": r["kol_name"], "platform": r["platform"], "cost": n("cost"), "aov": n("aov"),
                "base": {"imp": n("base_imp"), "ctr": n("base_ctr"), "cvr": n("base_cvr")},
                "pred": {"imp": n("pred_imp"), "clicks": n("pred_clicks"), "conv": n("pred_conv"), "revenue": n("pred_revenue")},
                "actual": actual}

    # ---------- 存檔 ----------
    def touch(self):
        """標記資料有修改（雲端同步用）。"""
        self.ts = int(time.time() * 1000)

    def save(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(KOLS_PATH, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id"] + FIELDS)
            for k in self.kols:
                w.writerow([k.get("id")] + [";".join(k.get("tags") or []) if c == "tags" else k.get(c, "") for c in FIELDS])
        with open(CAMPS_PATH, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(CAMP_COLS)
            for c in self.campaigns:
                a = c.get("actual") or {}
                w.writerow([c["id"], c["cid"], c["campaign"], c["date"], c["kol_id"], c["kol_name"], c["platform"],
                            c["cost"], c["aov"], c["base"]["imp"], c["base"]["ctr"], c["base"]["cvr"],
                            c["pred"]["imp"], c["pred"]["clicks"], c["pred"]["conv"], c["pred"]["revenue"],
                            a.get("imp", ""), a.get("clicks", ""), a.get("conv", ""), a.get("revenue", "")])
        with open(MODEL_PATH, "w", encoding="utf-8") as f:
            json.dump({"brief": self.brief, "calib": self.calib, "calib_history": self.calib_history,
                       "removed": self.removed, "pool_extra": self.pool_extra, "ts": self.ts}, f, ensure_ascii=False, indent=2)

    # ---------- KOL 增刪 ----------
    def upsert_kol(self, k):
        """同平台同帳號就更新，否則新增。回傳 'added' 或 'updated'。"""
        key = kol_key(k)
        self.removed = [r for r in self.removed if r["key"] != key]
        for i, x in enumerate(self.kols):
            if kol_key(x) == key:
                k["id"] = x["id"]
                self.kols[i] = k
                return "updated"
        self.kols.append(k)
        return "added"

    def remove_kol(self, kid):
        k = next((x for x in self.kols if x["id"] == kid), None)
        if not k:
            return None
        self.kols = [x for x in self.kols if x["id"] != kid]
        self.removed = [r for r in self.removed if r["key"] != kol_key(k)]
        self.removed.append({"key": kol_key(k), "kol": k, "date": today()})
        return k

    def restore_kol(self, key):
        r = next((x for x in self.removed if x["key"] == key), None)
        if not r:
            return None
        self.removed = [x for x in self.removed if x is not r]
        if not any(kol_key(x) == key for x in self.kols):
            self.kols.append(r["kol"])
        return r["kol"]

    def removed_keys(self):
        return {r["key"] for r in self.removed}

    def reset_kols(self):
        self.kols = sample_kols()

    def reset_model(self):
        self.campaigns = []
        self.calib = fresh_calib()
        self.calib_history = fresh_history()

    # ---------- 整包備份（格式跟網頁版相同，可以互相匯入） ----------
    def to_backup(self):
        camps = [{"id": c["id"], "cid": c["cid"], "campaign": c["campaign"], "date": c["date"], "kolId": c["kol_id"],
                  "kolName": c["kol_name"], "platform": c["platform"], "cost": c["cost"], "aov": c["aov"],
                  "base": c["base"], "pred": c["pred"], "actual": c["actual"]} for c in self.campaigns]
        b = self.brief
        brief = {"budget": b["budget"], "goal": b["goal"], "keywords": b["keywords"], "gender": b["gender"], "age": b["age"],
                 "platforms": b["platforms"], "cvr": b["cvr"], "aov": b["aov"], "maxKol": b["max_kol"], "excludeHigh": b["exclude_high"]}
        return {"app": "kol-decision", "version": 1, "exportedAt": datetime.now().isoformat(), "ts": self.ts,
                "state": {"kols": self.kols, "campaigns": camps, "calib": self.calib, "calibHistory": self.calib_history,
                          "brief": brief, "removed": self.removed, "poolExtra": self.pool_extra, "_ts": self.ts}}

    @staticmethod
    def read_backup(text):
        """檢查備份檔，回傳 (state 字典, 錯誤訊息)。"""
        try:
            pack = json.loads(text.lstrip("﻿"))
        except ValueError:
            return None, "這個檔案讀不懂，請確認是用「匯出全部資料」產生的 .json 檔。"
        st = pack.get("state") if isinstance(pack, dict) and pack.get("app") == "kol-decision" else None
        if not st or not isinstance(st.get("kols"), list):
            return None, "這不是 KOL 系統的備份檔。"
        return pack, None

    def apply_backup(self, pack):
        st = pack["state"]
        self.kols = [_norm_kol(k) for k in st["kols"]]
        self.campaigns = []
        for c in st.get("campaigns") or []:
            self.campaigns.append({"id": c.get("id") or uid(), "cid": c.get("cid") or "", "campaign": c.get("campaign", ""),
                                   "date": c.get("date", ""), "kol_id": c.get("kolId", c.get("kol_id", "")),
                                   "kol_name": c.get("kolName", c.get("kol_name", "")), "platform": c.get("platform", ""),
                                   "cost": c.get("cost", 0), "aov": c.get("aov", 0), "base": c["base"], "pred": c["pred"],
                                   "actual": c.get("actual") or c.get("_prev")})
        b = st.get("brief") or {}
        self.brief = {**DEFAULT_BRIEF, **{k: v for k, v in b.items() if k in DEFAULT_BRIEF}}
        if "maxKol" in b:
            self.brief["max_kol"] = b["maxKol"]
        if "excludeHigh" in b:
            self.brief["exclude_high"] = b["excludeHigh"]
        self.calib = {**fresh_calib(), **(st.get("calib") or {})}
        self.calib_history = st.get("calibHistory") or fresh_history()
        self.removed = st.get("removed") or []
        self.pool_extra = st.get("poolExtra") or {}
        self.ts = pack.get("ts") or st.get("_ts") or 0


# ---------- CSV ----------
def kols_to_csv(kols):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(FIELDS)
    for k in kols:
        w.writerow([";".join(k.get("tags") or []) if f == "tags" else k.get(f, "") for f in FIELDS])
    return buf.getvalue()


def template_csv():
    rows = []
    for k in sample_kols()[:3]:
        k["source"] = "手動填寫"
        rows.append(k)
    return kols_to_csv(rows)


def campaigns_to_csv(campaigns):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["campaign", "date", "kol", "platform", "cost", "pred_imp", "pred_clicks", "pred_conv",
                "actual_imp", "actual_clicks", "actual_conv", "actual_revenue"])
    for c in campaigns:
        a = c.get("actual") or {}
        w.writerow([c["campaign"], c["date"], c["kol_name"], c["platform"], c["cost"], round(c["pred"]["imp"]),
                    round(c["pred"]["clicks"]), round(c["pred"]["conv"]), a.get("imp", ""), a.get("clicks", ""),
                    a.get("conv", ""), a.get("revenue", "")])
    return buf.getvalue()


def norm_platform(s):
    s = str(s or "").strip().lower()
    if s in ("ig", "instagram"):
        return "IG"
    if s in ("yt", "youtube"):
        return "YouTube"
    if s in ("tiktok", "tt", "抖音"):
        return "TikTok"
    if s in ("x", "twitter"):
        return "X"
    return None


def import_csv(state, text, mode="merge"):
    """匯入 CSV 文字。回傳 (成功與否, 訊息)。"""
    rows = [r for r in csv.reader(io.StringIO(text.lstrip("﻿"))) if any(c.strip() for c in r)]
    if len(rows) < 2:
        return False, "沒有讀到資料。第一列要是欄位名稱，從第二列開始放 KOL。"
    head = [h.strip().lower() for h in rows[0]]
    need = ["name", "platform", "followers", "avg_views", "avg_likes", "avg_comments", "price"]
    miss = [n for n in need if n not in head]
    if miss:
        return False, "缺少必填欄位：" + "、".join(miss)

    ok, bad = [], []
    for i, r in enumerate(rows[1:]):
        o = {h: (r[j].strip() if j < len(r) else "") for j, h in enumerate(head)}
        num = lambda key, d: to_num(o.get(key, ""), d)
        plat = norm_platform(o.get("platform"))
        tags = split_tags(o.get("tags"))
        cat = o.get("category", "")
        k = {"id": "i" + uid(), "name": o.get("name", ""), "handle": o.get("handle", "").lstrip("@"), "platform": plat,
             "ig": o.get("ig", "").lstrip("@").lower(), "category": cat,
             "tags": tags or (list(CAT_TAGS.get(cat, [cat])) if cat else []),
             "followers": num("followers", None), "avg_views": num("avg_views", None), "avg_likes": num("avg_likes", None),
             "avg_comments": num("avg_comments", None), "posts_30d": num("posts_30d", 4), "growth_30d": num("growth_30d", 0),
             "price": num("price", None), "female_pct": clamp(num("female_pct", 50)),
             "main_age": o.get("main_age") if o.get("main_age") in AGES else "25-34", "source": o.get("source") or "CSV 匯入",
             "sp_ratio": o.get("sp_ratio"), "sp_n": o.get("sp_n"), "sp_share": o.get("sp_share")}
        _norm_sp(k)
        why = []
        if not k["name"]:
            why.append("沒有名稱")
        if not plat:
            why.append("平台無法辨識")
        for f in ("followers", "avg_views", "avg_likes", "avg_comments", "price"):
            if k[f] is None:
                why.append(f + " 不是數字")
        if why:
            bad.append(f"第 {i + 2} 列：{'、'.join(why)}")
        else:
            for f in NUM_FIELDS:
                k[f] = _clean_num(k[f])
            ok.append(k)

    rm = state.removed_keys()
    skipped = sum(1 for k in ok if kol_key(k) in rm)
    ok = [k for k in ok if kol_key(k) not in rm]
    if not ok and skipped:
        return False, f"檔案裡的 {skipped} 位都是已刪除的 KOL，所以沒有匯入。"
    if not ok:
        return False, "沒有可匯入的資料。" + "；".join(bad[:3])

    updated = 0
    if mode == "replace":
        state.kols = ok
    else:
        for k in ok:
            key = f"{k['platform']}|{(k['handle'] or k['name']).lower()}"
            idx = next((i for i, x in enumerate(state.kols) if f"{x['platform']}|{(x.get('handle') or x['name']).lower()}" == key), -1)
            if idx >= 0:
                k["id"] = state.kols[idx]["id"]
                state.kols[idx] = k
                updated += 1
            else:
                state.kols.append(k)
    no_tag = sum(1 for k in ok if not k["tags"])
    msg = f"匯入 {len(ok)} 位（其中更新 {updated} 位）。"
    if bad:
        msg += f"略過 {len(bad)} 列：{'；'.join(bad[:3])}"
    if no_tag:
        msg += f"有 {no_tag} 位沒有標籤，只有在不輸入需求關鍵字時才會被推薦。"
    if skipped:
        msg += f"略過 {skipped} 位已刪除的 KOL。"
    return not bad, msg
