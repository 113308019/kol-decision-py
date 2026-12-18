"""判斷文字內容的規則：是不是官方帳號、是不是簡體、抓標籤、找 IG 帳號。"""
import re

NOT_KOL = re.compile(r"官方|official|音樂|music|records|唱片|娛樂|entertainment|新聞|news|電視台|政府|部$|署|局$|協會|基金會|公司|集團|大學|醫院|vevo| - topic$", re.I)
PROMO_TAG = re.compile(r"留言|訂閱|蝦皮|商城|連結|合作|贊助|優惠|折扣|團購|抽獎|頻道|官網|line|ig|fb", re.I)
SIMPLIFIED = set("们这个说为东国时会来对发经过见长门问间关头实现点学书车马鸟龙电视听让给还没认气热习无边应该样产业专营养饮药医疗护体动运练节脑颈壳杨级际软件画视频")
STOP_TAGS = {"vlog", "youtube", "youtuber", "shorts", "short", "台灣", "taiwan", "tw", "影片", "video", "推薦", "分享", "教學",
             "日常", "生活", "記錄", "开箱", "開箱", "hd", "4k", "直播", "live", "ep", "免費"}
TOPIC_ZH = {"Health": "健康", "Physical_fitness": "健身", "Sport": "運動", "Food": "美食", "Tourism": "旅遊",
            "Technology": "科技", "Fashion": "時尚", "Physical_attractiveness": "美妝", "Lifestyle_(sociology)": "生活風格",
            "Video_game_culture": "遊戲", "Hobby": "嗜好", "Pet": "寵物", "Vehicle": "汽車", "Knowledge": "知識"}

# 影片說明裡代表業配的字詞（YouTube 的「含付費宣傳」標記之外，再用這個補強）
SPON_RE = re.compile(r"本(集|影片|片|支影片).{0,8}(由|感謝).{0,20}(贊助|提供|合作)|贊助商|業配|工商時間|#合作|#ad\b|#sponsored|"
                     r"sponsored by|paid promotion|感謝.{0,15}(贊助|合作夥伴)", re.I)

_CJK = re.compile(r"[一-鿿]")
_HASHTAG = re.compile(r"#([^\s#]{2,12})")


def sp_stats(vids):
    """業配表現：業配影片觀看中位數 ÷ 一般影片觀看中位數。vids 每筆要有 paid、views。"""
    def med(a):
        a = sorted(a)
        m = len(a) // 2
        return a[m] if len(a) % 2 else (a[m - 1] + a[m]) / 2
    sp = [v["views"] for v in vids if v["paid"]]
    no = [v["views"] for v in vids if not v["paid"]]
    ratio = round(med(sp) / med(no), 2) if sp and no and med(no) > 0 else None
    # 幾乎片片業配（一般影片不到 3 支）：沒有一般影片可比，業配就是他平常的觀看，業配表現算 1.0
    if ratio is None and len(sp) >= 6 and len(no) < 3:
        ratio = 1.0
    return {"sp_n": len(sp), "sp_share": round(len(sp) / len(vids), 2) if vids else 0, "sp_ratio": ratio}


def has_cjk(t):
    return bool(_CJK.search(t or ""))


def is_simplified(t):
    chars = _CJK.findall(t or "")
    hits = sum(1 for c in chars if c in SIMPLIFIED)
    return hits >= 3 and hits / max(1, len(chars)) > 0.03


def v_text(v):
    return (v["title"] + " " + " ".join(v["tags"]) + " " + v["desc"]).lower()


def extract_tags(videos, keywords, ch_title, topics):
    """從影片（或貼文）的標籤和 #hashtag 找出常出現的詞，最多 8 個。"""
    counts = {}
    kw = [k.lower() for k in keywords]
    ct = ch_title.lower()
    for v in videos:
        ws = {t.strip().lstrip("#") for t in v["tags"]}
        for h in _HASHTAG.findall(v["title"] + " " + v["desc"]):
            ws.add(h)
        for w in ws:
            low = w.lower()
            if (len(w) < 2 or len(w) > 12 or low in STOP_TAGS or PROMO_TAG.search(w) or is_simplified(w)
                    or ct in low or (low in ct and low not in kw)):
                continue
            counts[w] = counts.get(w, 0) + 1
    common = [w for w, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= 2]
    matched = [k for k in keywords if any(k.lower() in v_text(v) for v in videos)]
    out = []
    for t in [*matched, *common, *[TOPIC_ZH[t] for t in topics if t in TOPIC_ZH]]:
        if not any(x.lower() == t.lower() for x in out):
            out.append(t)
    return out[:8]


# ---------- IG 帳號 ----------
_BAD_HANDLES = {"p", "reel", "reels", "explore", "stories", "tv", "accounts", "com", "www", "https", "http"}
_RE_URL = re.compile(r"instagram\.com/([A-Za-z0-9._]+)", re.I)
_RE_AT = re.compile(r"(?:\bIG|Instagram|ＩＧ)\s*(?:帳號)?\s*[:：]?\s*@([A-Za-z0-9._]{2,30})", re.I | re.A)
_RE_COLON = re.compile(r"(?:\bIG|Instagram|ＩＧ)\s*(?:帳號)?\s*[:：]\s*([A-Za-z0-9._]{2,30})", re.I | re.A)
_VALID = re.compile(r"^[a-z0-9._]+$")


def find_ig_handles(text):
    """從頻道簡介、影片說明裡找 IG 帳號。"""
    out = []

    def add(h):
        h = (h or "").lower().rstrip(".")
        if len(h) >= 2 and _VALID.match(h) and h not in _BAD_HANDLES and h not in out:
            out.append(h)

    t = text or ""
    for rx in (_RE_URL, _RE_AT, _RE_COLON):
        for m in rx.finditer(t):
            add(m.group(1))
    return out


def count_ig_handles(texts):
    c = {}
    for t in texts:
        for h in find_ig_handles(t):
            c[h] = c.get(h, 0) + 1
    return c


_SPLIT_LIST = re.compile(r"[\s,，、;；]+")
_HANDLE_OK = re.compile(r"^[a-z0-9._]{1,30}$")


def parse_ig_handles(text):
    """把使用者貼的清單（@帳號、IG 網址）整理成帳號清單。"""
    out = []
    for t in _SPLIT_LIST.split(str(text or "")):
        t = t.strip()
        if not t:
            continue
        m = _RE_URL.search(t)
        h = (m.group(1) if m else t)
        h = re.sub(r"[/?#].*$", "", h.lstrip("@")).lower()
        if not _HANDLE_OK.match(h) or h in ("p", "reel", "reels", "explore", "stories", "tv"):
            continue
        if h not in out:
            out.append(h)
    return out
