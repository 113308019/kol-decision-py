"""Instagram 抓取：用 Meta 權杖查商業／創作者帳號，或從種子帳號的 @ 標註擴散找人。

Instagram 每小時大約只能查 200 次，所以：
- 查過的帳號存在快取（3 天內不再花額度，查不到的記 1 天）
- 被限制時記下恢復時間，已抓到的結果會保留
這些都存在 data/ig_state.json。
"""
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timezone

from core.storage import DATA_DIR
from core.utils import fmt, fmt_w, js_round, kol_key, today, uid

from .http import get_json
from .textutil import NOT_KOL, extract_tags, is_simplified

IG_BASE = "https://graph.facebook.com/v27.0/"
STATE_PATH = os.path.join(DATA_DIR, "ig_state.json")
TTL_OK = 3 * 86400e3
TTL_MISS = 86400e3
HOUR_MAX = 200
MISSING = object()

IG_POOL = {
    "健身": ["mattcabfitness", "jharxx", "chingkunlin", "uooqer", "chu124_", "conni3wu", "_tao.190.tao_", "guo_017", "tedy_dddd",
           "angelina.liuu", "coco__0531", "jessicababyfat", "ashlee_xiu", "candice_sweatlife", "may8572fit", "melody.wan", "hannah_lovelife"],
    "美食": ["77.food", "thisiskenyoung", "wangfulichef", "aaaron1023", "smallhandcook", "7_food_020291", "missjoey__food", "bichon_poodle",
           "maylifestyle04_", "chen__roro", "be11e.food", "eden_0522", "traveggo", "bgirl_anlei", "cutemo.love.disney", "eat.1025",
           "solo_guide", "jk__foodie", "foodieyaya", "neru.foodie"],
    "旅遊": ["yuting._.1108", "meimeeiiiiiiii", "gracetseng_0821", "witandfolly", "madvnz", "ygt1016", "bb211019", "annyu_liao",
           "golden___trip", "tai_chi___", "charmianchen", "ninawayliu", "qiuung", "alexhuang1221", "jaydenpax", "xtrachicha",
           "cathy2wildddd", "g_______v_______g"],
    "爬山": ["hiimpoca", "chris.in.taiwan", "cathy2wildddd", "omgitsunny", "alexhuang1221", "ninawayliu", "hersh__man", "zonaaa_____",
           "andrina_wild"],
    "遊戲": ["joemanweng", "sandykaka_", "xu_m1d", "miao11255", "angel20739", "senyeyezi", "asukachan0613", "a227795", "bimay_nagging",
           "lingjiepan", "6tan"],
    "音樂": ["nickthereal4sho", "yogalin_official", "foolandidiot_official", "waynes_so_sad", "momanddad_band", "lynnemusicke",
           "justice_0611", "michaelpao0324", "djrara0626", "bboychoco", "bboybojin", "cutesww0125", "tingyuoo", "shinyyyq", "jouyangshiu"],
    "籃球": ["blackielovelife", "jlin7"],
}

AUTO_CATS = [
    ("美妝保養", ["美妝", "彩妝", "保養", "化妝", "口紅", "唇膏", "底妝", "粉底", "眼影", "護膚", "skincare", "makeup", "beauty", "醫美", "香水"]),
    ("時尚穿搭", ["穿搭", "ootd", "時尚", "fashion", "outfit", "服飾", "搭配", "style", "包包", "球鞋", "sneaker"]),
    ("美食", ["美食", "餐廳", "好吃", "料理", "食譜", "吃貨", "food", "foodie", "咖啡", "甜點", "小吃", "火鍋", "燒肉", "拉麵", "早午餐"]),
    ("旅遊", ["旅遊", "旅行", "景點", "travel", "飯店", "住宿", "出國", "日本", "韓國", "露營", "trip"]),
    ("運動健身", ["健身", "重訓", "運動", "跑步", "fitness", "gym", "workout", "瑜珈", "yoga", "馬拉松", "籃球", "棒球", "排球", "羽球", "橄欖球", "衝浪"]),
    ("3C科技", ["3c", "科技", "手機", "iphone", "電腦", "筆電", "耳機", "tech", "apple", "android", "平板", "相機"]),
    ("遊戲", ["遊戲", "game", "gaming", "實況", "電競", "手遊", "switch", "ps5", "steam", "直播主"]),
    ("親子家庭", ["寶寶", "baby", "親子", "育兒", "媽媽", "爸爸", "小孩", "孩子", "家庭", "懷孕", "女兒", "兒子", "老婆", "老公"]),
    ("寵物", ["貓咪", "狗狗", "寵物", "毛孩", "cat", "dog", "pet", "喵", "汪", "柴犬", "柯基"]),
    ("汽車", ["汽車", "跑車", "改裝", "重機", "摩托車", "機車", "car", "車評", "試駕"]),
    ("音樂", ["音樂", "唱歌", "演唱會", "新歌", "music", "cover", "樂團", "mv", "專輯", "巡演"]),
    ("搞笑娛樂", ["搞笑", "短劇", "惡搞", "迷因", "喜劇", "爆笑", "整人", "綜藝", "節目", "演員", "幕後", "新片", "電影", "戲劇"]),
    ("攝影", ["攝影", "photography", "拍照", "portrait", "底片", "攝影師", "photographer"]),
]
UNCATEGORIZED = "其他／未分類"

BRAND_NAME = re.compile(r"官方|official|旗艦|門市|有限公司|公司|集團|品牌|brand|store|shop|商行|專賣|購物|mall|_tw$|\.tw$|taiwan$|hotel|飯店|診所|clinic|醫美|餐廳|cafe|咖啡廳|酒店|樂園|百貨|銀行|電信|基金會|協會|學校|大學|news|新聞|media|雜誌|magazine|電視|records|唱片|娛樂公司|經紀", re.I)
BRAND_BIO = re.compile(r"官方帳號|官方instagram|official account|營業時間|門市|訂購|客服|官網|有限公司|地址|預約|訂位|訂房|shopee|蝦皮|免運|line@|統編|服務專線|聯絡電話|分店|全台|新品上市|旗下", re.I)
TW_CUE = re.compile(r"台灣|臺灣|台北|臺北|新北|桃園|台中|臺中|台南|臺南|高雄|新竹|基隆|宜蘭|花蓮|台東|屏東|嘉義|彰化|雲林|苗栗|南投|澎湖|金門|🇹🇼|taiwan|taipei|kaohsiung|taichung", re.I)
HK_WORDS = re.compile(r"嘅|咗|唔|係咪|佢哋|喺|冇|啲|乜嘢|香港|hong ?kong", re.I)


class IGError(Exception):
    def __init__(self, msg, expired=False, rate=False, network=False):
        super().__init__(msg)
        self.expired, self.rate, self.network = expired, rate, network


def now_ms():
    return time.time() * 1000


def hhmm(ms):
    return datetime.fromtimestamp(ms / 1000).strftime("%H:%M")


def estimate_price_ig(f):
    """估計報價：5,000 + 粉絲數 × 0.2，四捨五入到千位。"""
    return js_round((5000 + f * 0.2) / 1000) * 1000


# ---------- 候選人資料庫 ----------
def pool_all(state):
    out = {k: list(v) for k, v in IG_POOL.items()}
    for k, v in (state.pool_extra or {}).items():
        lst = out.setdefault(k, [])
        for h in v:
            if h not in lst:
                lst.append(h)
    return out


def pool_has(state, h):
    h = str(h or "").lower()
    return any(h in v for v in pool_all(state).values())


def pool_learn(state, items):
    """把驗證過的新帳號加進候選人資料庫，回傳新增幾個。"""
    n = 0
    for cat, h in items:
        h = str(h).lower()
        if not cat or pool_has(state, h):
            continue
        state.pool_extra.setdefault(cat, []).append(h)
        n += 1
    return n


# ---------- 判斷規則 ----------
def auto_category(text):
    t = str(text or "").lower()
    best, best_n = None, 0
    for cat, kws in AUTO_CATS:
        n = sum(t.count(k) for k in kws)
        if n > best_n:
            best, best_n = cat, n
    return best if best_n >= 2 else UNCATEGORIZED


def looks_like_brand(bd):
    name = (bd.get("name") or "") + " " + (bd.get("username") or "")
    if BRAND_NAME.search(name):
        return "公司／品牌／店家（名稱判斷）"
    if BRAND_BIO.search(bd.get("biography") or ""):
        return "公司／品牌／店家（簡介判斷）"
    return None


def ig_region(text):
    """看文字的語言和地名，判斷是不是台灣創作者。"""
    t = str(text or "")
    kana = len(re.findall(r"[぀-ヿ]", t))
    hangul = len(re.findall(r"[가-힯]", t))
    thai = len(re.findall(r"[฀-๿]", t))
    cjk = len(re.findall(r"[一-鿿]", t))
    latin = len(re.findall(r"[A-Za-z]", t))
    tw = bool(TW_CUE.search(t))
    hk = len(HK_WORDS.findall(t))
    if kana >= 8 and kana > cjk * 0.2:
        return "看起來是日本創作者"
    if hangul >= 8:
        return "看起來是韓國創作者"
    if thai >= 8:
        return "看起來是泰國創作者"
    if is_simplified(t):
        return "以簡體中文為主"
    if hk >= 3 and not tw:
        return "看起來是香港創作者"
    if cjk < 15 and latin > 60 and not tw:
        return "貼文幾乎沒有中文，可能不是台灣創作者"
    return None


def _norm_handle(h):
    return re.sub(r"[._\d]", "", str(h or "").lower())


def looks_like_alias(h, name, seed_handles, seed_names):
    """被標註的帳號是不是種子本人的分身帳號。"""
    n = _norm_handle(h)
    for s in seed_handles:
        m = _norm_handle(s)
        if len(m) >= 4 and len(n) >= 4 and (m in n or n in m):
            return s
    nm = str(name or "").strip().lower()
    if len(nm) >= 2:
        for s, sn in seed_names.items():
            x = str(sn or "").strip().lower()
            if len(x) >= 2 and (nm == x or (len(x) >= 3 and x in nm) or (len(nm) >= 3 and nm in x)):
                return s
    return None


def _parse_ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("+0000", "+00:00").replace("Z", "+00:00"))
    except ValueError:
        return None


def ig_evaluate(bd, ctx):
    """把一個 IG 帳號的資料轉成 KOL，或回傳排除原因。回傳 ('ok', 結果) 或 ('ex', (名稱, 原因))。"""
    words, negs = ctx["words"], ctx["negs"]
    neg_hit = lambda t: any(n.lower() in t.lower() for n in negs)
    media = ((bd.get("media") or {}).get("data") or [])[:12]
    name = bd.get("name") or bd.get("username")
    bio = bd.get("biography") or ""
    if not media:
        return "ex", (name, "沒有公開貼文")
    posts = [{"title": m.get("caption") or "", "tags": [], "desc": "", "likes": m.get("like_count"),
              "comments": m.get("comments_count"), "views": m.get("view_count"), "time": _parse_ts(m.get("timestamp")) if m.get("timestamp") else None}
             for m in media]
    if is_simplified(" ".join(p["title"] for p in posts) + bio):
        return "ex", (name, "以簡體中文為主")
    fc = bd.get("followers_count") or 0
    flags = []
    if ctx["min_f"] and fc < ctx["min_f"]:
        flags.append(f"粉絲數 {fmt(fc)}，低於下限")
    if ctx["max_f"] and fc > ctx["max_f"]:
        flags.append(f"粉絲數 {fmt_w(fc)}，高於上限")
    if ctx["tw_only"]:
        bad = ig_region(name + "\n" + bio + "\n" + "\n".join(p["title"] for p in posts))
        if bad:
            flags.append(bad)
    if flags and ctx.get("hard"):
        return "ex", (name, re.sub(r"粉絲數 [\d,.萬]+，", "粉絲數", flags[0]))
    if negs and neg_hit(name + " " + bio):
        return "ex", (name, "名稱或簡介含排除詞")
    if NOT_KOL.search(name) and not NOT_KOL.search(" ".join(words)):
        return "ex", (name, "官方／媒體／機構帳號")
    frac = lambda f: sum(1 for p in posts if f(p)) / len(posts)
    if negs and frac(lambda p: neg_hit(p["title"])) >= 0.3:
        return "ex", (name, "近期貼文常出現排除詞")
    share, low = None, False
    if words:
        share = frac(lambda p: any(w.lower() in p["title"].lower() for w in words) and not (negs and neg_hit(p["title"])))
        low = share < 0.25 and not any(w.lower() in (name + " " + bio).lower() for w in words)
        if low and ctx.get("strict"):
            return "ex", (name, "近期貼文提到相關詞的比例太低")

    def avg_of(a):
        a = [x for x in a if x is not None]
        return js_round(sum(a) / len(a)) if a else None

    likes = avg_of([p["likes"] for p in posts])
    comments = avg_of([p["comments"] for p in posts])
    views = avg_of([p["views"] for p in posts])
    est_views = views is None
    now = datetime.now(timezone.utc)
    auto = auto_category("\n".join(p["title"] for p in posts) + "\n" + bio + "\n" + bio) if ctx.get("auto") else None
    tags = [t for t in extract_tags(posts, words, bd.get("username") or "", [])
            if not (len(name) >= 2 and name.lower() in t.lower())]
    k = {"id": "g" + uid(), "name": name, "handle": bd.get("username"), "platform": "IG", "category": auto or ctx["label"],
         "tags": tags, "followers": fc, "avg_views": (likes or 0) * 10 if est_views else views, "avg_likes": likes or 0,
         "avg_comments": comments or 0,
         "posts_30d": sum(1 for p in posts if p["time"] and (now - p["time"]).total_seconds() <= 30 * 86400),
         "growth_30d": 0, "price": estimate_price_ig(fc), "female_pct": ctx["female"], "main_age": ctx["age"],
         "source": f"Instagram API {today()}（報價與受眾為估計{'，觀看數以按讚 ×10 估計' if est_views else ''}）", "ig": ""}
    if auto and auto != UNCATEGORIZED and auto not in k["tags"]:
        k["tags"].insert(0, auto)
    return "ok", {"k": k, "share": share, "est_views": est_views, "low": low, "flags": flags,
                  "raw": {"bio": bio, "caps": [p["title"] for p in posts]}}


# ---------- API 與額度管理 ----------
class InstagramAPI:
    def __init__(self):
        self.token = ""
        self.me = None          # {page, id, username}
        self.accts = []
        self.usage = None       # {pct, wait}
        self.hits = 0           # 這次用了幾次快取
        self._lock = threading.Lock()
        self._store = self._load()

    # 存檔
    def _load(self):
        try:
            with open(STATE_PATH, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        return {"calls": d.get("calls", []), "block": d.get("block", 0), "cache": d.get("cache", {}), "me": d.get("me")}

    def _save(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(self._store, f, ensure_ascii=False)

    # 額度
    def calls(self):
        n = now_ms()
        return [t for t in self._store["calls"] if n - t < 36e5]

    def _count_call(self):
        with self._lock:
            self._store["calls"] = self.calls() + [now_ms()]
            self._save()

    def blocked_until(self):
        b = self._store.get("block") or 0
        return b if b > now_ms() else 0

    def clear_block(self):
        with self._lock:
            self._store["block"] = 0
            self._save()

    def _set_block(self):
        minutes = (self.usage or {}).get("wait")
        if not minutes:
            a = self.calls()
            minutes = math.ceil((a[0] + 36e5 - now_ms()) / 6e4) if a else 60
            if len(a) < HOUR_MAX * 0.6:
                minutes = 60
        minutes = max(10, min(60, minutes or 60))
        with self._lock:
            self._store["block"] = now_ms() + minutes * 6e4
            self._save()

    def _read_usage(self, headers):
        h = {k.lower(): v for k, v in headers.items()}
        try:
            if h.get("x-app-usage"):
                j = json.loads(h["x-app-usage"])
                self.usage = {**(self.usage or {}), "pct": max(j.get("call_count", 0), j.get("total_time", 0), j.get("total_cputime", 0))}
            if h.get("x-business-use-case-usage"):
                j = json.loads(h["x-business-use-case-usage"])
                for lst in j.values():
                    for x in lst if isinstance(lst, list) else [lst]:
                        if not x:
                            continue
                        p = max(x.get("call_count", 0), x.get("total_time", 0), x.get("total_cputime", 0))
                        self.usage = {**(self.usage or {}), "pct": max(p, (self.usage or {}).get("pct", 0)),
                                      "wait": x.get("estimated_time_to_regain_access", 0)}
        except (ValueError, AttributeError):
            pass

    def rate_msg(self):
        b = self.blocked_until()
        when = f"預計 {hhmm(b)} 左右恢復。" if b else ""
        return (f"Instagram 暫時限制查詢（Meta 規定每小時大約 {HOUR_MAX} 次，滾動計算）。{when}"
                "已經抓到的結果會保留，已查過的帳號也存在快取，之後再抓不會重複花額度。")

    def quota_text(self):
        n = len(self.calls())
        cn = sum(1 for k in self._store["cache"] if not k.startswith("seed:"))
        t = f"這台電腦近一小時查了 {n} 次 Instagram（Meta 上限大約每小時 {HOUR_MAX} 次，用滾動一小時計算）"
        if self.usage and self.usage.get("pct"):
            t += f"；Meta 回報目前用量 {self.usage['pct']}%"
        t += f"。已快取 {cn} 個帳號，3 天內再抓不花額度。"
        b = self.blocked_until()
        if b:
            t += f"\n目前被限制，預計 {hhmm(b)} 左右恢復。"
        elif n >= HOUR_MAX * 0.75:
            t += " 快到上限了，建議一次少抓幾個。"
        return t

    # 呼叫 API
    def get(self, path, params):
        if self.blocked_until():
            raise IGError(self.rate_msg(), rate=True)
        try:
            status, d, headers = get_json(IG_BASE + path, {**params, "access_token": self.token})
        except Exception as e:
            raise IGError("無法連到 Instagram，請確認網路。", network=True) from e
        self._count_call()
        self._read_usage(headers)
        err = d.get("error")
        if err or status == 429:
            code = (err or {}).get("code")
            if code == 190:
                raise IGError("權杖無效或已過期，請重新產生並延長成 60 天版本。", expired=True)
            if status == 429 or code in (4, 17, 32, 613) or (isinstance(code, int) and 80000 <= code <= 80014):
                self._set_block()
                raise IGError(self.rate_msg(), rate=True)
            raise IGError((err or {}).get("message") or "Instagram API 錯誤")
        return d

    # 快取
    def cache_get(self, key, limit=0):
        e = self._store["cache"].get(key)
        if not e:
            return MISSING
        age = now_ms() - e["t"]
        if e["v"] is None:
            return None if age < TTL_MISS else MISSING
        if age > TTL_OK:
            return MISSING
        if limit and e.get("n", 0) < limit and e.get("mc", 0) > e.get("n", 0):
            return MISSING
        return e["v"]

    def cache_put(self, key, v, limit=0, mc=0):
        with self._lock:
            c = self._store["cache"]
            c[key] = {"t": now_ms(), "n": limit or 0, "mc": mc or 0, "v": v}
            if len(c) > 400:
                for k in sorted(c, key=lambda k: c[k]["t"])[:len(c) - 400]:
                    del c[k]
            self._save()

    @staticmethod
    def _slim(bd):
        m = (bd.get("media") or {}).get("data") or []
        return {"username": bd.get("username"), "name": bd.get("name"), "biography": bd.get("biography"),
                "followers_count": bd.get("followers_count"), "media_count": bd.get("media_count"),
                "media": {"data": [{**x, "caption": str(x.get("caption") or "")[:800]} for x in m]}}

    def raw(self, h, limit, no_cache=False):
        """查一個帳號（business_discovery）。查不到回傳 None。"""
        key = str(h).lower()
        if not no_cache:
            c = self.cache_get(key, limit)
            if c is not MISSING:
                self.hits += 1
                return c
        try:
            fields = (f"business_discovery.username({h}){{username,name,biography,followers_count,media_count,"
                      f"media.limit({limit}){{caption,like_count,comments_count,view_count,media_type,timestamp}}}}")
            r = self.get(self.me["id"], {"fields": fields})
            bd = r.get("business_discovery")
            if not no_cache:
                self.cache_put(key, self._slim(bd) if bd else None, limit, bd.get("media_count") if bd else 0)
            return bd
        except IGError as e:
            if e.expired or e.rate or e.network:
                raise
            if not no_cache:
                self.cache_put(key, None, limit)
            return None

    # 連線
    def connect(self, token):
        """回傳 (成功與否, 訊息)。成功後 self.accts、self.me 會有值。"""
        self.token, self.me, self.accts = token.strip(), None, []
        if not self.token:
            return False, "請先貼上權杖。"
        tk = self.token[-16:]
        saved = self._store.get("me")
        if saved and saved.get("tk") == tk and saved.get("accts") and (not saved.get("exp") or saved["exp"] * 1000 > now_ms()):
            self.accts = saved["accts"]
            self.me = self.accts[0]
            ds = ""
            if saved.get("exp"):
                dt = datetime.fromtimestamp(saved["exp"])
                ds = f"，權杖 {dt.year}/{dt.month}/{dt.day} 到期（剩 {round((saved['exp'] * 1000 - now_ms()) / 864e5)} 天）"
            return True, f"連線成功：@{self.me['username']}{ds}。"
        r = self.get("me/accounts", {"fields": "name,instagram_business_account{id,username}", "limit": 100})
        pages = r.get("data") or []
        self.accts = [{"page": p["name"], "id": p["instagram_business_account"]["id"], "username": p["instagram_business_account"]["username"]}
                      for p in pages if p.get("instagram_business_account")]
        if not self.accts:
            if pages:
                return False, "權杖可以用，但你的粉絲專頁都沒有連結 IG 專業帳號。請在 IG App 的「編輯個人檔案 → 粉絲專頁」連結後，重新產生權杖。"
            return False, "權杖可以用，但查不到任何粉絲專頁。產生權杖時，授權視窗請選「所有粉絲專頁和 Instagram 帳號」，並確認有勾 business_management 權限。"
        self.me = self.accts[0]
        exp_txt = ""
        try:
            d = self.get("debug_token", {"input_token": self.token})
            t = (d.get("data") or {}).get("expires_at")
            if t == 0 or (t and t > time.time() + 86400):
                with self._lock:
                    self._store["me"] = {"tk": tk, "accts": self.accts, "exp": t or 0}
                    self._save()
            if t == 0:
                exp_txt = "，權杖不會過期"
            elif t:
                days = (t * 1000 - now_ms()) / 864e5
                dt = datetime.fromtimestamp(t)
                if days < 1:
                    exp_txt = f"。注意：這是短效權杖，大約 {max(1, round(days * 24 * 60))} 分鐘後過期，請照下方說明延長成 60 天版本"
                else:
                    exp_txt = f"，權杖 {dt.year}/{dt.month}/{dt.day} 到期（剩 {round(days)} 天）"
        except IGError:
            pass
        return "注意" not in exp_txt, f"連線成功：@{self.me['username']}{exp_txt}。"


def make_ctx(words, negs, label, female, age, min_f, max_f, tw_only, **extra):
    from core.utils import clamp
    ctx = {"words": words, "negs": negs, "label": label or (words[0] if words else "Instagram"), "female": clamp(female),
           "age": age, "min_f": max(0, int(min_f or 0)), "max_f": int(max_f or 0), "tw_only": tw_only,
           "strict": False, "auto": False, "hard": False}
    ctx.update(extra)
    return ctx


def _finish(state, found):
    rm = state.removed_keys()
    for r in found:
        r["removed"] = kol_key(r["k"]) in rm
        r["exists"] = any(kol_key(x) == kol_key(r["k"]) for x in state.kols)
    return found


def fetch_accounts(api, state, handles, ctx, progress):
    """抓清單上的帳號。回傳 {found, excluded, stopped, msg}。"""
    handles = handles[:50]
    found, excluded, stopped = [], [], 0
    api.hits = 0
    for i, h in enumerate(handles):
        progress(f"抓取 @{h}（{i + 1}/{len(handles)}）", i / len(handles))
        try:
            bd = api.raw(h, 12)
        except IGError as e:
            if not e.rate:
                raise
            stopped = len(handles) - i
            break
        if not bd:
            excluded.append((h, "找不到帳號，或不是商業／創作者帳號"))
            continue
        kind, r = ig_evaluate(bd, ctx)
        if kind == "ex":
            excluded.append(r)
            continue
        r["brand"] = looks_like_brand(bd)
        found.append(r)
    for r in found:
        r["src"] = "資料庫" if pool_has(state, r["k"]["handle"]) else ""
    hit_txt = f"（其中 {api.hits} 個用快取，沒花額度）" if api.hits else ""
    if stopped:
        msg = (f"先顯示已抓到的 {len(found)} 位{hit_txt}。還有 {stopped} 個帳號沒抓：{api.rate_msg()}"
               "恢復後程式開著會自動接著抓，或到時候再按一次「抓取清單上的帳號」也可以。")
    else:
        msg = f"完成：抓到 {len(found)} 位，排除 {len(excluded)} 個帳號{hit_txt}。"
    return {"found": _finish(state, found), "excluded": excluded, "stopped": stopped, "msg": msg}


def snowball(api, state, seeds, ctx, max_cand, progress):
    """從種子帳號貼文裡的 @ 標註找新創作者。回傳 {found, excluded, stopped, msg}。"""
    seeds = seeds[:15]
    max_cand = max(5, min(60, int(max_cand or 30)))
    excluded = []
    known = set(seeds) | {str(k.get("handle", "")).lower() for k in state.kols if k["platform"] == "IG"}
    mentions, seed_names = {}, {}
    posts_read = seeds_ok = text_posts = stopped = 0
    api.hits = 0
    for i, s in enumerate(seeds):
        progress(f"讀取種子 @{s} 的貼文（{i + 1}/{len(seeds)}）", 0.3 * i / len(seeds))
        sd = api.cache_get("seed:" + s)
        if sd is MISSING:
            try:
                bd = api.raw(s, 50, True) or api.raw(s, 25, True)
                if bd:
                    caps = [m.get("caption") or "" for m in ((bd.get("media") or {}).get("data") or [])]
                    after = (((bd.get("media") or {}).get("paging") or {}).get("cursors") or {}).get("after")
                    for _ in range(2):
                        if not after:
                            break
                        try:
                            r2 = api.get(api.me["id"], {"fields": f"business_discovery.username({s}){{media.after({after}).limit(50){{caption}}}}"})
                            m2 = (r2.get("business_discovery") or {}).get("media") or {}
                            more = [m.get("caption") or "" for m in m2.get("data", [])]
                            if not more:
                                break
                            caps += more
                            after = ((m2.get("paging") or {}).get("cursors") or {}).get("after")
                        except IGError as e:
                            if e.expired or e.network:
                                raise
                            break
                    text = "\n".join(caps) + "\n" + (bd.get("biography") or "")
                    ms = []
                    for m in re.findall(r"@([A-Za-z0-9._]{2,30})", text):
                        h = m.lower().rstrip(".")
                        if h and h not in ms:
                            ms.append(h)
                    sd = {"username": bd.get("username"), "name": bd.get("name") or "", "n": len(caps),
                          "textN": sum(1 for c in caps if c.strip()), "mentions": ms}
                else:
                    sd = None
                api.cache_put("seed:" + s, sd)
            except IGError as e:
                if not e.rate:
                    raise
                stopped = len(seeds) - i
                break
        else:
            api.hits += 1
        if not sd:
            excluded.append((s, "種子帳號查不到（要是商業或創作者帳號）"))
            continue
        seeds_ok += 1
        seed_names[s] = sd["name"]
        posts_read += sd["n"]
        text_posts += sd["textN"]
        for h in sd["mentions"]:
            if h not in known:
                mentions.setdefault(h, set()).add(sd["username"])

    if stopped:
        return {"found": [], "excluded": excluded, "stopped": stopped,
                "msg": f"讀完 {seeds_ok} 個種子，還有 {stopped} 個種子沒讀：{api.rate_msg()}恢復後程式開著會自動接著跑。"}
    cands = sorted(mentions.items(), key=lambda x: -len(x[1]))[:max_cand]
    total = len(mentions)
    if not cands:
        if seeds_ok:
            msg = (f"讀了 {seeds_ok} 個種子共 {posts_read} 篇貼文（{text_posts} 篇有文字），內文裡沒有 @ 標註其他帳號。"
                   "很多創作者是用「照片標註」或「共同創作」功能標人，這兩種 Instagram API 讀不到，所以要換幾個習慣在內文 @ 別人的種子"
                   "（例如常發合作、團購、出遊合照的人），或改從 YouTube 影片說明裡的來賓帳號開始。")
        else:
            msg = "種子帳號都查不到。"
        return {"found": [], "excluded": excluded, "stopped": 0, "msg": msg}

    found = []
    for i, (h, by) in enumerate(cands):
        progress(f"檢查被標註的 @{h}（{i + 1}/{len(cands)}）", 0.3 + 0.7 * i / len(cands))
        alias0 = looks_like_alias(h, "", seeds, {})
        if alias0:
            excluded.append((h, f"疑似種子本人的其他帳號（@{alias0}）"))
            continue
        try:
            bd = api.raw(h, 12)
        except IGError as e:
            if not e.rate:
                raise
            stopped = len(cands) - i
            break
        if not bd:
            excluded.append((h, "個人帳號或查不到（只能查商業／創作者帳號）"))
            continue
        alias = looks_like_alias(bd.get("username"), bd.get("name"), seeds, seed_names)
        if alias:
            excluded.append((bd.get("name") or h, f"疑似種子本人的其他帳號（@{alias}）"))
            continue
        brand = looks_like_brand(bd)
        if brand:
            excluded.append((bd.get("name") or h, brand))
            continue
        kind, r = ig_evaluate(bd, ctx)
        if kind == "ex":
            excluded.append(r)
            continue
        r["by"] = sorted(by)
        r["brand"] = None
        found.append(r)

    cat_n = {}
    for r in found:
        cat_n[r["k"]["category"]] = cat_n.get(r["k"]["category"], 0) + 1
    found.sort(key=lambda r: (r["k"]["category"] == UNCATEGORIZED, -cat_n[r["k"]["category"]], r["k"]["category"],
                              r["low"], -len(r["by"]), -r["k"]["followers"]))
    hit_txt = f"（{api.hits} 次用快取，沒花額度）" if api.hits else ""
    if stopped:
        msg = (f"先顯示已檢查的結果：{len(found)} 位是創作者{hit_txt}。還有 {stopped} 個被標註的帳號沒檢查：{api.rate_msg()}"
               "恢復後程式開著會自動接著跑。")
    else:
        more = f"（還有 {total - len(cands)} 個沒檢查，可以調高上限再跑一次）" if total > len(cands) else ""
        msg = (f"完成：讀了 {seeds_ok} 個種子共 {posts_read} 篇貼文，找到 {total} 個被標註的帳號，檢查了 {len(cands)} 個，"
               f"{len(found)} 位是創作者{more}{hit_txt}。")
    return {"found": _finish(state, found), "excluded": excluded, "stopped": stopped, "msg": msg}
