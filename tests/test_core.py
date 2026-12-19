"""計算核心的測試。執行：python -m unittest discover tests"""
import importlib.util
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.calibrate import blended, calib_targets, demo_campaigns, fresh_calib, mape  # noqa: E402
from core.constants import DEFAULT_BRIEF, sample_kols  # noqa: E402
from core.recommend import recommend  # noqa: E402
from core.scoring import evaluate, fit_of, metrics, reasons, sp_ok  # noqa: E402
from core.storage import AppState, import_csv  # noqa: E402


def kol(name):
    return next(k for k in sample_kols() if k["name"] == name)


class ScoringTest(unittest.TestCase):
    def test_metrics_by_hand(self):
        # 小鹿的保養日記：粉絲 86,000、平均觀看 24,000、讚 2,600、留言 180、報價 18,000
        m = metrics(kol("小鹿的保養日記"))
        self.assertAlmostEqual(m["er"], (2600 + 180) / 86000)
        self.assertAlmostEqual(m["reach"], 24000 / 86000)
        self.assertAlmostEqual(m["cpm"], 18000 / 24000 * 1000)
        self.assertEqual(m["risk"], 0)

    def test_youtube_er_uses_views(self):
        # 真實大頻道（HowFun）：訂閱 154 萬、平均觀看 27.8 萬、讚＋留言約 4,361
        # 用訂閱數當分母只有 0.28%，會被誤判成假粉絲；用觀看數當分母是 1.57%，正常
        k = {"platform": "YouTube", "followers": 1540000, "avg_views": 277548, "avg_likes": 4116,
             "avg_comments": 245, "posts_30d": 11, "growth_30d": 0, "price": 393000}
        m = metrics(k)
        self.assertAlmostEqual(m["er"], (4116 + 245) / 277548)
        self.assertFalse(any("假粉絲" in f["t"] for f in m["flags"]))
        # IG 還是除以粉絲數
        self.assertAlmostEqual(metrics({**k, "platform": "IG"})["er"], (4116 + 245) / 1540000)

    def test_two_sponsored_videos_enough(self):
        # 2 支業配、比值 3.77 → 調整後 (2×3.77+2)/4 = 2.385，算「證實很會業配」；1 支不算
        self.assertTrue(sp_ok({"sp_n": 2, "sp_ratio": 3.77}))
        self.assertFalse(sp_ok({"sp_n": 1, "sp_ratio": 5}))
        self.assertFalse(sp_ok({"sp_n": 2, "sp_ratio": 0.5}))

    def test_fake_follower_risk(self):
        # Vivi 美妝實驗室：留言只有 4、互動率很低 → 高風險
        m = metrics(kol("Vivi 美妝實驗室"))
        self.assertEqual(m["level"], "high")

    def test_fit(self):
        f = fit_of(kol("小鹿的保養日記"), DEFAULT_BRIEF)
        self.assertEqual(f["matched"], ["美妝", "保養"])
        self.assertEqual(f["cat"], 60)

    def test_total_by_hand(self):
        e = evaluate(kol("小鹿的保養日記"), DEFAULT_BRIEF, fresh_calib())
        expected = sum(e["w"][x] * e["s"][x] for x in e["w"]) - e["penalty"]
        self.assertAlmostEqual(e["total"], expected)
        self.assertAlmostEqual(e["total"], 77.4, places=1)


class RecommendTest(unittest.TestCase):
    def test_default_brief(self):
        r = recommend(sample_kols(), DEFAULT_BRIEF, fresh_calib())
        self.assertEqual([e["k"]["id"] for e in r["picked"]], ["s57", "s1", "s18", "s27", "s66"])
        self.assertLessEqual(sum(e["k"]["price"] for e in r["picked"]), DEFAULT_BRIEF["budget"])


class CalibrateTest(unittest.TestCase):
    def test_blended_moves_half_way(self):
        self.assertEqual(blended(1, 4), 2)
        self.assertEqual(blended(1.2, None), 1.2)

    def test_demo(self):
        camps = demo_campaigns(sample_kols(), fresh_calib())
        filled = [c for c in camps if c["actual"]]
        self.assertEqual(len(filled), 4)
        self.assertAlmostEqual(calib_targets(camps)["TikTok"]["views"], 0.72, places=4)
        self.assertAlmostEqual(mape(filled, "imp"), 0.1325, places=4)


class ImportTest(unittest.TestCase):
    def test_remove_and_refill(self):
        # 預算 5 萬：移除第一名，其他人不動，空出的錢夠請下一位，就遞補進來
        kols, cal = sample_kols(), fresh_calib()
        br = {**DEFAULT_BRIEF, "budget": 50000}
        r0 = recommend(kols, br, cal)
        drop = r0["picked"][0]["k"]["id"]
        r1 = recommend(kols, br, cal, {drop})
        ids = {e["k"]["id"] for e in r1["picked"]}
        others = {e["k"]["id"] for e in r0["picked"]} - {drop}
        self.assertNotIn(drop, ids)
        self.assertTrue(others <= ids)
        self.assertEqual([e["k"]["id"] for e in r1["removed"]], [drop])
        self.assertTrue(all(e["refill"] == (e["k"]["id"] not in others) for e in r1["picked"]))
        self.assertTrue(any(e["refill"] for e in r1["picked"]))
        self.assertLessEqual(sum(e["k"]["price"] for e in r1["picked"]), 50000)

    def test_remove_without_refill(self):
        # 預算 15 萬：空出的 3.4 萬請不起其他符合條件的人，就不遞補，剩餘預算加回他的報價
        kols, cal = sample_kols(), fresh_calib()
        r0 = recommend(kols, DEFAULT_BRIEF, cal)
        drop = r0["picked"][0]["k"]
        r1 = recommend(kols, DEFAULT_BRIEF, cal, {drop["id"]})
        self.assertEqual(len(r1["picked"]), len(r0["picked"]) - 1)
        self.assertFalse(any(e["refill"] for e in r1["picked"]))
        self.assertEqual(r1["left"], r0["left"] + drop["price"])

    def test_demo_campaigns_without_samples(self):
        # 只匯入真實資料、沒有內建範例 KOL 時，改用目前需求推薦的人做模擬結案
        kols = [k for k in sample_kols() if k["id"] not in ("s18", "s1", "s13", "s27", "s3")]
        camps = demo_campaigns(kols, fresh_calib(), DEFAULT_BRIEF)
        self.assertGreaterEqual(len(camps), 1)
        self.assertTrue(camps[0]["campaign"].startswith("模擬結案"))
        self.assertTrue(any(c["actual"] for c in camps))

    def test_import_merge(self):
        st = AppState()
        text = "name,platform,followers,avg_views,avg_likes,avg_comments,price\n新人,IG,1000,100,10,1,500\n"
        ok, msg = import_csv(st, text)
        self.assertTrue(ok, msg)
        self.assertEqual(len(st.kols), 68)


class SponsorTest(unittest.TestCase):
    def test_sp_stats_uses_medians(self):
        from services.textutil import sp_stats
        vids = [{"paid": i % 5 == 0, "views": 90000 if i % 5 == 0 else 100000} for i in range(30)]
        self.assertEqual(sp_stats(vids), {"sp_n": 6, "sp_share": 0.2, "sp_ratio": 0.9})

    def test_cross_genre_creator_gets_in(self):
        # 搞笑短劇頻道跟「美妝、保養」關鍵字不符，但業配表現好 → 走受眾契合路線，被推薦
        r = recommend(sample_kols(), DEFAULT_BRIEF, fresh_calib())
        cross = [e for e in r["picked"] if e["f"]["cross"]]
        self.assertEqual([e["k"]["handle"] for e in cross], ["weird.life.lab"])
        self.assertIn("跨類型創作者", reasons(cross[0], DEFAULT_BRIEF)["good"][0])

    def test_no_sponsor_data_no_cross(self):
        k = dict(kol("創意短劇工作室"), sp_n=0, sp_ratio=None)
        self.assertEqual(fit_of(k, DEFAULT_BRIEF)["cat"], 0)

    def test_cross_needs_audience_fit(self):
        # 很會業配的美妝創作者（受眾多是 18–24 歲女性），不會因為業配好就被推薦給男性 3C 產品
        br = dict(DEFAULT_BRIEF, keywords="3C、科技", gender="male", age="25-34")
        self.assertFalse(fit_of(kol("甜甜妝容"), br)["cross"])
        self.assertTrue(fit_of(kol("甜甜妝容"), dict(DEFAULT_BRIEF, keywords="咖啡機"))["cross"])

    def test_weak_sponsor_warning(self):
        e = evaluate(kol("美妝課代表 Erin"), DEFAULT_BRIEF, fresh_calib())
        self.assertIn("業配容易掉量", reasons(e, DEFAULT_BRIEF)["bad"][0])


class SampleTest(unittest.TestCase):
    def test_sample_size(self):
        kols = sample_kols()
        self.assertGreaterEqual(len(kols), 50)
        self.assertTrue(any(k["category"] == "居家改造" for k in kols))


HAS_DS = all(importlib.util.find_spec(m) for m in ("pandas", "sklearn", "openpyxl", "matplotlib"))


@unittest.skipUnless(HAS_DS, "需要 pandas、scikit-learn、openpyxl")
class DataScienceTest(unittest.TestCase):
    def test_ml_trains_and_predicts(self):
        from core import ml
        r = ml.train(sample_kols(), "avg_views")
        self.assertGreater(r["r2_test"], 0.5)
        self.assertGreater(ml.predict_one(r, 100000, 0.03, "IG"), 0)

    def test_analysis_groups(self):
        from core import analysis
        df = analysis.by_group(sample_kols(), "platform")
        self.assertEqual(set(df.index), {"IG", "YouTube", "TikTok", "X"})
        self.assertEqual(int(df["人數"].sum()), 67)

    def test_excel_report(self):
        import os
        import tempfile

        import openpyxl
        from core.report import export_excel
        r = recommend(sample_kols(), DEFAULT_BRIEF, fresh_calib())
        path = os.path.join(tempfile.mkdtemp(), "report.xlsx")
        export_excel(r, DEFAULT_BRIEF, path, "測試專案")
        wb = openpyxl.load_workbook(path)
        self.assertEqual(wb.sheetnames, ["摘要", "推薦名單", "全部 KOL 評分"])
        self.assertEqual(wb["推薦名單"].max_row, len(r["picked"]) + 1)


if __name__ == "__main__":
    unittest.main()


class FakeYouTube:
    """假的 YouTube API：一個「什麼都拍、片片業配」的頻道，和一個不相關的頻道。"""

    def __init__(self):
        self.ch = {
            "UC_how": ("HowFun", 1490000, 8, lambda i: {"title": f"第 {i} 集 超展開短劇", "desc": "本影片由某品牌贊助", "paid": True}),
            "UC_misc": ("隨便聊聊頻道", 50000, 1, lambda i: {"title": f"日常 vlog {i}", "desc": "生活紀錄", "paid": False}),
        }

    def get(self, endpoint, params):
        if endpoint == "search":
            items = [{"snippet": {"channelId": cid}} for cid, c in self.ch.items() for _ in range(c[2])]
            return {"items": items}
        if endpoint == "channels":
            return {"items": [{"id": cid, "snippet": {"title": c[0], "description": "台灣的創作者頻道", "country": "TW"},
                               "statistics": {"subscriberCount": str(c[1])},
                               "contentDetails": {"relatedPlaylists": {"uploads": "PL" + cid}}, "status": {}}
                              for cid, c in self.ch.items()]}
        if endpoint == "playlistItems":
            cid = params["playlistId"][2:]
            return {"items": [{"contentDetails": {"videoId": f"{cid}_{i}", "videoPublishedAt": "2026-12-01T00:00:00Z"}}
                              for i in range(30)]}
        if endpoint == "videos":
            out = []
            for vid in params["id"].split(","):
                cid, i = vid.rsplit("_", 1)
                v = self.ch[cid][3](int(i))
                out.append({"id": vid, "snippet": {"title": v["title"], "description": v["desc"], "categoryId": "23"},
                            "statistics": {"viewCount": "400000", "likeCount": "9000", "commentCount": "600"},
                            "status": {}, "paidProductPlacementDetails": {"hasPaidProductPlacement": v["paid"]}})
            return {"items": out}
        raise AssertionError(endpoint)


class SearchFilterTest(unittest.TestCase):
    def test_all_sponsored_channel_gets_ratio(self):
        from services.textutil import sp_stats
        vids = [{"paid": True, "views": 1000} for _ in range(10)]
        self.assertEqual(sp_stats(vids)["sp_ratio"], 1.0)

    def test_creator_not_dropped_for_low_keyword_share(self):
        from services.youtube_api import search_creators
        r = search_creators(FakeYouTube(), "HowHow", "HowHow、業配、搞笑")
        names = [x["k"]["name"] for x in r["results"]]
        self.assertIn("HowFun", names)
        self.assertNotIn("隨便聊聊頻道", names)
        how = next(x["k"] for x in r["results"] if x["k"]["name"] == "HowFun")
        self.assertEqual(how["sp_n"], 30)
        self.assertEqual(how["sp_ratio"], 1.0)
