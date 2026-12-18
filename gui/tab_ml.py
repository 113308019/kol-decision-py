"""分頁 8：機器學習。用 scikit-learn 線性迴歸，從粉絲數、互動率、平台預測平均觀看數或報價。"""
import tkinter as tk
from tkinter import ttk

from core.constants import PLAT_LABEL, PLATFORMS
from core.utils import fmt, fmt_w, to_num

from .theme import C
from .widgets import ScrollFrame, empty_box, lab, panel

TARGETS = [("avg_views", "平均觀看數"), ("price", "報價")]
COEF_NAMES = {"log_followers": "log(粉絲數)", "er": "互動率", "is_YouTube": "是 YouTube", "is_TikTok": "是 TikTok", "is_X": "是 X"}


class MLTab:
    def __init__(self, app, page):
        self.app = app
        self.res = {}
        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        p = sf.inner
        self.title = lab(p, "機器學習預測", "h2")
        self.title.pack(anchor="w")
        lab(p, "用 scikit-learn 的線性迴歸，從「粉絲數、互動率、平台」預測平均觀看數和報價。資料切成 75% 訓練、25% 測試，"
               "用模型沒看過的測試資料檢查準不準。名單改變時會重新訓練。", "hint", wrap=1100).pack(anchor="w")
        try:
            from core import ml
            from .charts import ChartFrame
        except ImportError as e:
            empty_box(p, f"這個分頁需要 scikit-learn、pandas、matplotlib，請先執行 pip install -r requirements.txt（缺少：{e.name}）").pack(fill="x", pady=16)
            self.ml = None
            return
        self.ml = ml
        self.kpis = tk.Frame(p, bg=C["line"])
        self.kpis.pack(fill="x", pady=(16, 0))

        cols = tk.Frame(p, bg=C["paper"])
        cols.pack(fill="x", pady=(16, 24))
        cols.grid_columnconfigure(0, weight=6, uniform="c")
        cols.grid_columnconfigure(1, weight=5, uniform="c")
        left = panel(cols)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        right = panel(cols)
        right.grid(row=0, column=1, sticky="nsew")

        b = left.body
        lab(b, "測試資料：預測值與實際值", "h3").pack(anchor="w")
        lab(b, "點越靠近虛線，預測越準。", "hint").pack(anchor="w")
        self.v_target = tk.StringVar(value=TARGETS[0][1])
        ttk.Combobox(b, textvariable=self.v_target, values=[t[1] for t in TARGETS], state="readonly", width=12).pack(anchor="w", pady=(8, 0))
        self.v_target.trace_add("write", lambda *_: self._scatter())
        self.chart = ChartFrame(b, size=(6, 4.6))
        self.chart.pack(fill="both", expand=True, pady=(8, 0))

        b = right.body
        lab(b, "試算一位新的 KOL", "h3").pack(anchor="w")
        lab(b, "輸入數字，看模型預測的觀看數和報價，跟原本的固定公式比較。", "hint", wrap=440).pack(anchor="w")
        form = tk.Frame(b, bg=C["surface"])
        form.pack(fill="x", pady=(10, 0))
        self.v_plat = tk.StringVar(value="Instagram")
        self.v_f = tk.StringVar(value="80000")
        self.v_er = tk.StringVar(value="3")
        for i, (title, w) in enumerate([("平台", lambda f: ttk.Combobox(f, textvariable=self.v_plat, values=[PLAT_LABEL[x] for x in PLATFORMS],
                                                                          state="readonly", width=10)),
                                        ("粉絲數", lambda f: ttk.Entry(f, textvariable=self.v_f, width=12)),
                                        ("互動率（%）", lambda f: ttk.Entry(f, textvariable=self.v_er, width=8))]):
            cell = tk.Frame(form, bg=C["surface"])
            cell.grid(row=0, column=i, sticky="w", padx=(0, 12))
            lab(cell, title, "small").pack(anchor="w")
            w(cell).pack(anchor="w")
        for v in (self.v_plat, self.v_f, self.v_er):
            v.trace_add("write", lambda *_: self._predict())
        self.out = tk.Frame(b, bg=C["line"])
        self.out.pack(fill="x", pady=(14, 0))
        self.note = lab(b, "", "hint", wrap=440)
        self.note.pack(anchor="w", pady=(8, 0))
        lab(b, "模型係數", "h3").pack(anchor="w", pady=(16, 4))
        self.coef = lab(b, "", "hint", wrap=440)
        self.coef.pack(anchor="w")

    def render(self):
        if not self.ml:
            return
        try:
            self.res = {t: self.ml.train(self.app.state.kols, t) for t, _ in TARGETS}
        except ValueError as e:
            self.res = {}
            self.title.configure(text="機器學習預測")
            self.note.configure(text=str(e))
            return
        v, pr = self.res["avg_views"], self.res["price"]
        mult = 10 ** v["coef"]["log_followers"]   # 自然對數模型：粉絲 ×10 → 觀看 ×10^b
        self.title.configure(text=f"粉絲數每多 10 倍，平均觀看約變成 {mult:.1f} 倍")
        for w in self.kpis.winfo_children():
            w.destroy()
        cells = [("觀看數模型 測試 R²", f"{v['r2_test']:.2f}"), ("觀看數 平均誤差", f"{v['mae_pct']:.0%}"),
                 ("報價模型 測試 R²", f"{pr['r2_test']:.2f}"), ("報價 平均誤差", f"{pr['mae_pct']:.0%}"),
                 ("訓練／測試筆數", f"{v['n_train']}／{v['n_test']}")]
        for i, (k, val) in enumerate(cells):
            c = tk.Frame(self.kpis, bg=C["surface"], padx=18, pady=12)
            c.grid(row=0, column=i, sticky="nsew", padx=(1 if i == 0 else 0, 1), pady=1)
            self.kpis.grid_columnconfigure(i, weight=1, uniform="k")
            lab(c, k, "small").pack(anchor="w")
            lab(c, val, "num_xl").pack(anchor="w")
        self.coef.configure(text="\n".join(
            f"{name}：" + "、".join(f"{COEF_NAMES.get(k, k)} {x:+.2f}" for k, x in self.res[t]["coef"].items())
            for t, name in TARGETS) + "\n目標值先取對數，所以係數代表「乘幾倍」的關係。")
        self._scatter()
        self._predict()

    def _scatter(self):
        if not self.res:
            return
        from .charts import draw_pred_scatter
        key = dict((b, a) for a, b in TARGETS)[self.v_target.get()]
        r = self.res[key]
        draw_pred_scatter(self.chart.fig, r["y_test"], r["y_pred"], r["platforms"], f"{self.v_target.get()}（{r['n_test']} 筆測試資料）")
        self.chart.redraw()

    def _predict(self):
        if not self.res:
            return
        plat = {PLAT_LABEL[x]: x for x in PLATFORMS}.get(self.v_plat.get(), "IG")
        f = to_num(self.v_f.get(), None)
        er = to_num(self.v_er.get(), None)
        for w in self.out.winfo_children():
            w.destroy()
        if not f or f <= 0 or er is None or er < 0:
            self.note.configure(text="粉絲數要大於 0，互動率要填數字。")
            return
        views = self.ml.predict_one(self.res["avg_views"], f, er / 100, plat)
        price = self.ml.predict_one(self.res["price"], f, er / 100, plat)
        formula = (8000 + f * 0.25) if plat == "YouTube" else (5000 + f * 0.2) if plat == "IG" else None
        cells = [("預測平均觀看", fmt_w(views)), ("預測報價", f"NT${fmt(round(price / 1000) * 1000)}"),
                 ("原本公式估的報價", f"NT${fmt(round(formula / 1000) * 1000)}" if formula else "沒有公式")]
        for i, (k, val) in enumerate(cells):
            c = tk.Frame(self.out, bg=C["surface"], padx=14, pady=10)
            c.grid(row=0, column=i, sticky="nsew", padx=(1 if i == 0 else 0, 1), pady=1)
            self.out.grid_columnconfigure(i, weight=1, uniform="o")
            lab(c, k, "small").pack(anchor="w")
            lab(c, val, "num_l").pack(anchor="w")
        self.note.configure(text=f"模型是從目前名單的 {self.res['avg_views']['n']} 位 KOL 學出來的，會考慮平台和互動率；原本的公式只看粉絲數。"
                            if formula else "TikTok 和 X 原本沒有報價公式，模型可以補上這一塊。")
