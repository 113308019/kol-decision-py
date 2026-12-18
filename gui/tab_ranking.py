"""分頁 2：KOL 排名。依「推薦組合」的條件計算分數，點一列看細節。"""
import tkinter as tk
from tkinter import ttk

from core.constants import BENCH, PARTS, PART_LABEL, PLAT_LABEL, PLATFORMS
from core.scoring import evaluate, num_str, partner_of, sp_text
from core.utils import fmt, fmt_w, is_num, js_round, pct, signed_pct

from .theme import C
from .widgets import ScrollFrame, bind_tree, clear, empty_box, lab, legend, platform_chip, risk_badge, score_bar, table, tag_row

SORTS = [("total", "依綜合分"), ("er", "依互動率"), ("followers", "依粉絲數"), ("risk", "依風險（高到低）"),
         ("cpm", "依每千次觀看成本（低到高）")]


class RankingTab:
    def __init__(self, app, page):
        self.app = app
        self.open_ids = set()
        self._job = None
        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        p = sf.inner
        lab(p, "KOL 排名", "h2").pack(anchor="w")
        lab(p, "分數依「推薦組合」頁的條件計算，藍色標籤代表符合需求關鍵字。點一列看細節。", "hint").pack(anchor="w")

        fl = tk.Frame(p, bg=C["paper"])
        fl.pack(fill="x", pady=(16, 8))
        self.v_plat = tk.StringVar(value="全部平台")
        self.v_q = tk.StringVar()
        self.v_sort = tk.StringVar(value=SORTS[0][1])
        ttk.Combobox(fl, textvariable=self.v_plat, values=["全部平台"] + [PLAT_LABEL[x] for x in PLATFORMS], state="readonly",
                     width=12).pack(side="left", padx=(0, 8))
        e = ttk.Entry(fl, textvariable=self.v_q, width=24)
        e.pack(side="left", padx=(0, 8))
        e.insert(0, "")
        lab(fl, "篩選標籤或名稱", "hint").pack(side="left", padx=(0, 16))
        ttk.Combobox(fl, textvariable=self.v_sort, values=[s[1] for s in SORTS], state="readonly", width=24).pack(side="left")
        for v in (self.v_plat, self.v_sort):
            v.trace_add("write", lambda *_: self.render())
        self.v_q.trace_add("write", lambda *_: self._later())
        legend(p).pack(anchor="w", pady=(0, 10))

        self.list = tk.Frame(p, bg=C["paper"])
        self.list.pack(fill="x", pady=(0, 24))

    def _later(self):
        if self._job:
            self.app.root.after_cancel(self._job)
        self._job = self.app.root.after(250, self.render)

    def render(self):
        self._job = None
        st, br = self.app.state, self.app.state.brief
        plat_rev = {PLAT_LABEL[x]: x for x in PLATFORMS}
        pf = plat_rev.get(self.v_plat.get())
        q = self.v_q.get().strip().lower()
        lst = [evaluate(k, br, st.calib) for k in st.kols
               if (not pf or k["platform"] == pf)
               and (not q or any(q in str(t or "").lower() for t in [k["name"], k.get("category"), *(k.get("tags") or [])]))]
        sort = dict((v, k) for k, v in SORTS).get(self.v_sort.get(), "total")
        keyf = {"total": lambda e: -e["total"], "er": lambda e: -e["m"]["er"] / BENCH[e["k"]["platform"]]["er"],
                "followers": lambda e: -e["k"]["followers"], "risk": lambda e: -e["m"]["risk"],
                "cpm": lambda e: e["m"]["cpm"] / BENCH[e["k"]["platform"]]["cpm"]}[sort]
        lst.sort(key=keyf)

        clear(self.list)
        if not lst:
            empty_box(self.list, "沒有符合篩選條件的 KOL。").pack(fill="x")
            return
        for i, e in enumerate(lst):
            self._row(i, e, br)

    def _row(self, i, e, br):
        k = e["k"]
        outer = tk.Frame(self.list, bg=C["line"])
        outer.pack(fill="x", pady=(0, 8))
        box = tk.Frame(outer, bg=C["surface"])
        box.pack(fill="x", padx=1, pady=1)
        s = tk.Frame(box, bg=C["surface"], padx=16, pady=10, cursor="hand2")
        s.pack(fill="x")
        s.grid_columnconfigure(1, weight=1)
        lab(s, str(i + 1), "num", fg=C["muted"], width=3).grid(row=0, column=0, sticky="w")
        nb = tk.Frame(s, bg=C["surface"])
        nb.grid(row=0, column=1, sticky="w", padx=(4, 12))
        top = tk.Frame(nb, bg=C["surface"])
        top.pack(anchor="w")
        lab(top, k["name"], "bold").pack(side="left", padx=(0, 8))
        platform_chip(top, k["platform"]).pack(side="left")
        bot = tk.Frame(nb, bg=C["surface"])
        bot.pack(anchor="w", pady=(2, 0))
        tag_row(bot, e, 3).pack(side="left", padx=(0, 8))
        risk_badge(bot, e["m"]["level"]).pack(side="left")
        for col, (t1, t2, w) in enumerate([("粉絲", fmt_w(k["followers"]), 90), ("互動率", pct(e["m"]["er"], 2), 80)], start=2):
            f = tk.Frame(s, bg=C["surface"], width=w)
            f.grid(row=0, column=col, sticky="w", padx=(0, 12))
            lab(f, t1, "small").pack(anchor="w")
            lab(f, t2, "hint", fg=C["ink"]).pack(anchor="w")
            s.grid_columnconfigure(col, minsize=w)
        score_bar(s, e, width=220, height=12).grid(row=0, column=4, padx=(0, 12))
        lab(s, str(js_round(e["total"])), "num_xl", width=3, anchor="e").grid(row=0, column=5, sticky="e")

        detail = tk.Frame(box, bg=C["surface"])
        state = {"built": False}

        def toggle(_e=None):
            kid = k["id"]
            if detail.winfo_ismapped():
                detail.pack_forget()
                self.open_ids.discard(kid)
            else:
                if not state["built"]:
                    self._detail(detail, e, br)
                    state["built"] = True
                detail.pack(fill="x")
                self.open_ids.add(kid)

        bind_tree(s, "<Button-1>", toggle)
        if k["id"] in self.open_ids:
            self.open_ids.discard(k["id"])
            toggle()

    def _detail(self, d, e, br):
        k, m, b = e["k"], e["m"], BENCH[e["k"]["platform"]]
        tk.Frame(d, bg=C["line"], height=1).pack(fill="x")
        body = tk.Frame(d, bg=C["surface"], padx=16, pady=14)
        body.pack(fill="x")
        for c in range(3):
            body.grid_columnconfigure(c, weight=1, uniform="d")

        c1 = tk.Frame(body, bg=C["surface"])
        c1.grid(row=0, column=0, sticky="nw", padx=(0, 16))
        lab(c1, "指標與平台基準", "h3").pack(anchor="w", pady=(0, 4))
        table(c1, ["指標", "這位", f"{PLAT_LABEL[k['platform']]} 基準"], [
            ["互動率", pct(m["er"], 2), pct(b["er"], 1)],
            ["觀看／粉絲", pct(m["reach"], 0), pct(b["reach"], 0)],
            ["每千次觀看成本", f"NT${fmt(m['cpm'])}", f"NT${b['cpm']}"],
            ["留言／按讚", pct(m["cl"], 1), "—"],
            ["近 30 天發文", f"{fmt(k['posts_30d'])} 篇", "—"],
            ["近 30 天粉絲成長", f"{num_str(k['growth_30d'])}%", "—"],
            ["業配觀看÷一般影片", sp_text(k), "100%"],
        ], num_cols=(1, 2)).pack(anchor="w", fill="x")

        c2 = tk.Frame(body, bg=C["surface"])
        c2.grid(row=0, column=1, sticky="nw", padx=(0, 16))
        lab(c2, "分數組成", "h3").pack(anchor="w", pady=(0, 4))
        rows = [[PART_LABEL[x], js_round(e["s"][x]), f"{js_round(e['w'][x] * 100)}%", f"{e['parts'][x]:.1f}"] for x in PARTS]
        rows.append(["風險扣分", m["risk"], "50%", f"−{e['penalty']:.1f}"])
        rows.append([("綜合分", {"bold": True}), "", "", (f"{e['total']:.1f}", {"bold": True})])
        table(c2, ["面向", "原始分", "權重", "得分"], rows, num_cols=(1, 2, 3)).pack(anchor="w", fill="x")

        c3 = tk.Frame(body, bg=C["surface"])
        c3.grid(row=0, column=2, sticky="nw")
        lab(c3, "風險檢查", "h3").pack(anchor="w")
        if m["flags"]:
            for f in m["flags"]:
                lab(c3, f"● {f['t']}（+{f['p']}）", "hint", fg=C["bad"], wrap=340).pack(anchor="w", pady=1)
        else:
            lab(c3, "沒有發現異常。", "hint").pack(anchor="w")
        p = e["p"]
        lab(c3, "單篇預期成效", "h3").pack(anchor="w", pady=(14, 0))
        lab(c3, f"曝光 {fmt_w(p['imp'])}，點擊 {fmt_w(p['clicks'])}，轉換 {fmt(p['conv'])} 筆，報價 NT${fmt(k['price'])}，"
                f"預估 ROI {signed_pct(p['roi'])}。", "hint", wrap=340).pack(anchor="w")
        lab(c3, "內容標籤", "h3").pack(anchor="w", pady=(14, 4))
        tag_row(c3, e, 20).pack(anchor="w")
        lab(c3, f"資料來源：{k.get('source') or '—'}", "hint", wrap=340).pack(anchor="w", pady=(10, 0))
        ttk.Button(c3, text="刪除這位 KOL", style="SmallDanger.TButton", command=lambda: self._remove(k["id"])).pack(anchor="w", pady=(10, 0))

        cross = self._cross(e, br)
        if cross:
            cross(body).grid(row=1, column=0, columnspan=3, sticky="w", pady=(16, 0))

    def _cross(self, e, br):
        st = self.app.state
        p = partner_of(e["k"], st.kols)
        if not p:
            if e["k"]["platform"] == "YouTube" and e["k"].get("ig"):
                return lambda parent: lab(parent, f"這位也有 IG（@{e['k']['ig']}），到「Instagram 抓取」抓他的數據後，這裡會並排比較兩個平台。", "hint")
            return None
        a = e if e["k"]["platform"] == "YouTube" else evaluate(p, br, st.calib)
        b = evaluate(p, br, st.calib) if e["k"]["platform"] == "YouTube" else e
        er_a, er_b = a["m"]["er"] / BENCH["YouTube"]["er"], b["m"]["er"] / BENCH["IG"]["er"]

        def cell(text, better):
            return (text, {"bold": True}) if better else text

        def row(label, fa, fb, better):
            if better is None:
                return [label, fa, fb]
            return [label, cell(fa, better), cell(fb, not better)]

        cpm = lambda x: f"NT${fmt(x)}" if is_num(x) else "—"
        rows = [
            row("粉絲／訂閱", fmt_w(a["k"]["followers"]), fmt_w(b["k"]["followers"]), a["k"]["followers"] >= b["k"]["followers"]),
            row("平均觀看", fmt_w(a["k"]["avg_views"]), fmt_w(b["k"]["avg_views"]), a["k"]["avg_views"] >= b["k"]["avg_views"]),
            row("互動率（相對平台基準）", f"{pct(a['m']['er'], 2)}（{er_a:.1f} 倍）", f"{pct(b['m']['er'], 2)}（{er_b:.1f} 倍）", er_a >= er_b),
            row("每千次觀看成本", cpm(a["m"]["cpm"]), cpm(b["m"]["cpm"]), a["m"]["cpm"] <= b["m"]["cpm"]),
            row("估計報價", f"NT${fmt(a['k']['price'])}", f"NT${fmt(b['k']['price'])}", None),
            row("綜合分", js_round(a["total"]), js_round(b["total"]), a["total"] >= b["total"]),
        ]
        best = "YouTube" if a["total"] >= b["total"] else "Instagram"

        def build(parent):
            f = tk.Frame(parent, bg=C["surface"])
            lab(f, "跨平台比較", "h3").pack(anchor="w", pady=(0, 4))
            table(f, ["", "YouTube", "Instagram"], rows, num_cols=(1, 2)).pack(anchor="w")
            lab(f, f"以目前的合作條件來看，{best} 的綜合分較高。互動率用「相對平台基準幾倍」比較，因為各平台的正常水準不同。", "hint",
                wrap=700).pack(anchor="w", pady=(6, 0))
            return f
        return build

    def _remove(self, kid):
        k = self.app.state.remove_kol(kid)
        if not k:
            return
        self.app.persist()
        self.app.render_all()
        self.app.toast(f"已刪除 {k['name']}，可以到「資料與模型」頁還原")
