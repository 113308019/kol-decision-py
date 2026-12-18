"""YouTube 即時搜尋：用關鍵字找台灣的 YouTuber，排除不適合的頻道。"""
import re
from datetime import datetime, timezone

from core.scoring import sp_ok
from core.utils import clamp, js_round, kol_key, split_tags, today, uid

from .http import NetworkError, get_json
from .textutil import NOT_KOL, SPON_RE, count_ig_handles, extract_tags, find_ig_handles, has_cjk, is_simplified, sp_stats, v_text

YT_BASE = "https://www.googleapis.com/youtube/v3/"
NETWORK_MSG = "無法連到 YouTube，請確認電腦有連上網路。"


class YouTubeError(Exception):
    pass


def estimate_price(subs):
    """估計報價：8,000 + 訂閱數 × 0.25，四捨五入到千位。"""
    return js_round((8000 + subs * 0.25) / 1000) * 1000


class YouTubeAPI:
    def __init__(self, key):
        self.key = key

    def get(self, path, params):
        status, d, _ = get_json(YT_BASE + path, {**params, "key": self.key})
        if d.get("error"):
            err = d["error"]
            reason = ((err.get("errors") or [{}])[0] or {}).get("reason", "")
            if reason == "quotaExceeded":
                raise YouTubeError("今天的 API 額度用完了，明天再試")
            if reason == "keyInvalid" or "API key not valid" in (err.get("message") or ""):
                raise YouTubeError("API key 不正確")
            raise YouTubeError(err.get("message") or "YouTube API 錯誤")
        return d

    def test(self):
        self.get("videoCategories", {"part": "snippet", "regionCode": "TW"})


def _parse_time(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def search_creators(api, q, words_text="", negs_text="", label="", female=50, age="25-34", want=15, min_subs=10000,
                    state=None, progress=lambda text, frac=None: None):
    """搜尋創作者。回傳 {results, excluded, guests}；progress(文字, 進度0~1) 用來更新畫面。"""
    words = split_tags(words_text) or split_tags(q)
    negs = split_tags(negs_text)
    label = label.strip() or (words[0] if words else q)
    female = clamp(female)
    want = max(1, min(30, int(want or 15)))
    min_subs = max(0, int(min_subs or 0))
    neg_hit = lambda t: any(n.lower() in t.lower() for n in negs)
    music_ok = any("音樂" in w or re.search("music", w, re.I) for w in words)
    excluded = []

    progress(f"搜尋「{q}」相關影片中…", 0.05)
    hits, token = {}, None
    for _ in range(2):
        p = {"part": "snippet", "q": q, "type": "video", "regionCode": "TW", "relevanceLanguage": "zh-Hant", "maxResults": 50}
        if token:
            p["pageToken"] = token
        r = api.get("search", p)
        for it in r.get("items", []):
            c = it["snippet"]["channelId"]
            hits[c] = hits.get(c, 0) + 1
        token = r.get("nextPageToken")
        if not token:
            break
    ids = list(hits)
    if not ids:
        progress("找不到相關影片，換個關鍵字試試。", None)
        return {"results": [], "excluded": [], "guests": {}, "empty": True}

    progress("讀取頻道資料中…", 0.15)
    chans = []
    for i in range(0, len(ids), 50):
        r = api.get("channels", {"part": "snippet,statistics,contentDetails,topicDetails,status", "id": ",".join(ids[i:i + 50])})
        chans.extend(r.get("items", []))

    pre = []
    for ch in chans:
        st, sn = ch.get("statistics", {}), ch.get("snippet", {})
        title, desc = sn.get("title", ""), sn.get("description", "")
        if st.get("hiddenSubscriberCount"):
            continue
        subs = int(st.get("subscriberCount") or 0)
        if subs < min_subs:
            continue
        if sn.get("country") and sn["country"] != "TW":
            excluded.append((title, "頻道地區不是台灣")); continue
        if not has_cjk(title + desc):
            excluded.append((title, "不是中文頻道")); continue
        if is_simplified(title + desc):
            excluded.append((title, "以簡體中文為主")); continue
        if (ch.get("status") or {}).get("madeForKids"):
            excluded.append((title, "兒童頻道")); continue
        if negs and neg_hit(title + " " + desc):
            excluded.append((title, "頻道名稱或簡介含排除詞")); continue
        if NOT_KOL.search(title):
            excluded.append((title, "官方／媒體／機構帳號")); continue
        topics = [u.split("/")[-1] for u in (ch.get("topicDetails") or {}).get("topicCategories", [])]
        if not music_ok and topics and all(re.search("music", t, re.I) for t in topics):
            excluded.append((title, "音樂頻道")); continue
        pre.append({"ch": ch, "subs": subs, "hits": hits[ch["id"]], "topics": topics,
                    "ch_match": any(w.lower() in (title + desc).lower() for w in words)})

    pre.sort(key=lambda c: (-c["hits"], -int(c["ch_match"]), -c["subs"]))
    check = pre[:max(want * 2, 20)]
    scored = []
    now = datetime.now(timezone.utc)
    for i, c in enumerate(check):
        title = c["ch"]["snippet"]["title"]
        progress(f"檢查近期影片內容：{title}（{i + 1}/{len(check)}）", 0.2 + 0.8 * i / len(check))
        try:
            # 抓最近 30 支：一般指標看前 12 支，業配表現看全部 30 支（一樣只花 1 單位額度）
            pl = api.get("playlistItems", {"part": "contentDetails", "maxResults": 30,
                                           "playlistId": c["ch"]["contentDetails"]["relatedPlaylists"]["uploads"]})
            items30 = pl.get("items", [])
            items = items30[:12]
            if not items:
                excluded.append((title, "沒有近期影片")); continue
            times = [t for t in (_parse_time(x["contentDetails"].get("videoPublishedAt")) for x in items) if t]
            order = [x["contentDetails"]["videoId"] for x in items30]
            vs = api.get("videos", {"part": "snippet,statistics,status,paidProductPlacementDetails", "id": ",".join(order)})
            vids_all = []
            for v in sorted(vs.get("items", []), key=lambda v: order.index(v["id"]) if v.get("id") in order else 99):
                sn, stt = v.get("snippet", {}), v.get("statistics", {})
                desc_all = sn.get("description") or ""
                paid = bool((v.get("paidProductPlacementDetails") or {}).get("hasPaidProductPlacement")) or bool(SPON_RE.search(desc_all))
                vids_all.append({"paid": paid, "title": sn.get("title") or "", "tags": sn.get("tags") or [], "desc": desc_all[:400], "full": desc_all[:3000],
                             "cat": sn.get("categoryId"), "kids": bool((v.get("status") or {}).get("madeForKids")),
                             "views": int(stt.get("viewCount") or 0),
                             "likes": int(stt["likeCount"]) if stt.get("likeCount") is not None else None,
                             "comments": int(stt["commentCount"]) if stt.get("commentCount") is not None else None})
            vids = vids_all[:12]
            if not vids:
                excluded.append((title, "沒有近期影片")); continue
            frac = lambda f: sum(1 for v in vids if f(v)) / len(vids)
            if is_simplified(" ".join(v["title"] for v in vids)):
                excluded.append((title, "影片以簡體中文為主")); continue
            if not music_ok and frac(lambda v: v["cat"] == "10") >= 0.5:
                excluded.append((title, "近期影片多為音樂")); continue
            if frac(lambda v: v["cat"] == "25") >= 0.5:
                excluded.append((title, "近期影片多為新聞")); continue
            if frac(lambda v: v["kids"]) >= 0.5:
                excluded.append((title, "兒童頻道")); continue
            if negs and frac(lambda v: neg_hit(v_text(v))) >= 0.3:
                excluded.append((title, "近期影片常出現排除詞")); continue
            share = frac(lambda v: any(w.lower() in v_text(v) for w in words) and not (negs and neg_hit(v_text(v))))
            sp = sp_stats(vids_all)
            # 不因「近期影片很少提到相關詞」就排除的兩種頻道：
            # 1. 搜尋結果裡出現 5 支以上影片 → 跟關鍵字高度相關（例如直接搜尋創作者名字）
            # 2. 業配表現證實很好（至少 3 支業配、業配不太掉量）→ 跨類型創作者，交給受眾契合路線判斷
            if share < 0.25 and c["hits"] < 5 and not sp_ok(sp):
                excluded.append((title, "近期影片提到相關詞的比例太低")); continue

            def avg_of(a):
                a = [x for x in a if x is not None]
                return js_round(sum(a) / len(a)) if a else 0

            c["data"] = {"avg_views": avg_of([v["views"] for v in vids]), "avg_likes": avg_of([v["likes"] for v in vids]),
                         "avg_comments": avg_of([v["comments"] for v in vids]),
                         "posts_30d": sum(1 for t in times if (now - t).total_seconds() <= 30 * 86400)}
            c["share"] = share
            c["score"] = 3 * share + 0.5 * min(c["hits"], 3) + (1 if c["ch_match"] else 0)
            c["tags"] = extract_tags(vids, words, title, c["topics"])
            c["sp"] = sp
            own = find_ig_handles(c["ch"]["snippet"].get("description") or "")
            cnt = count_ig_handles([v["full"] for v in vids])
            freq = sorted(cnt.items(), key=lambda x: -x[1])
            c["ig"] = own[0] if own else (freq[0][0] if freq and freq[0][1] >= max(2, len(vids) * 0.5) else "")
            c["guests"] = [h for h, _ in freq if h != c["ig"] and h not in own]
            scored.append(c)
        except NetworkError:
            raise
        except Exception:
            excluded.append((title, "讀取失敗"))

    scored.sort(key=lambda c: (-c["score"], -c["subs"]))
    guests = {}
    for c in scored:
        for h in c.get("guests", []):
            guests.setdefault(h, set()).add(c["ch"]["snippet"]["title"])

    rm_keys = state.removed_keys() if state else set()
    results = []
    for c in scored[:want]:
        sn = c["ch"]["snippet"]
        handle = (sn.get("customUrl") or c["ch"]["id"]).lstrip("@")
        k = {"id": "y" + uid(), "name": sn["title"], "handle": handle, "platform": "YouTube", "category": label, "tags": c["tags"],
             "followers": c["subs"], **c["data"], "growth_30d": 0, "price": estimate_price(c["subs"]), "female_pct": female,
             "main_age": age, "source": f"YouTube API {today()}（報價與受眾為估計）", "ig": c["ig"] or "", **c["sp"]}
        results.append({"k": k, "ig": c["ig"], "share": c["share"], "removed": kol_key(k) in rm_keys,
                        "exists": bool(state) and any(kol_key(x) == kol_key(k) for x in state.kols)})
    progress(f"完成：找到 {len(results)} 位，排除 {len(excluded)} 個頻道。", 1)
    return {"results": results, "excluded": excluded, "guests": guests}
