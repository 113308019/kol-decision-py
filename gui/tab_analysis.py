"""分頁 7：資料分析。用 pandas 比較各分類、各平台的平均 CPM、互動率。"""
import tkinter as tk
from tkinter import ttk

from core.constants import PLAT_LABEL
from core.utils import fmt, pct

from .theme import C
from .widgets import ScrollFrame, clear, empty_box, lab, panel, table

VIEWS = [("category", "依分類"), ("platform", "依平台")]
METRICS = [("平均CPM", "平均 CPM", lambda v: f"NT${fmt(v)}", True), ("平均互動率", "平均互動率", lambda v: pct(v, 1), False),
           ("人數", "人數", lambda v: f"{int(v)} 位", False)]


class AnalysisTab:
    def __init__(self, app, page):
        self.app = app
        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        p = sf.inner
        self.title = lab(p, "資料分析", "h2")
        self.title.pack(anchor="w")
        lab(p, "把目前名單依分類或平台分組，用 pandas 算平均值畫成長條圖，看哪一類 KOL 比較划算。名單改變時會自動更新。", "hint").pack(anchor="w")
        try:
            from core import analysis
            from .charts import ChartFrame
        except ImportError as e:
            empty_box(p, f"這個分頁需要 pandas 和 matplotlib，請先執行 pip install -r requirements.txt（缺少：{e.name}）").pack(fill="x", pady=16)
            self.analysis = None
            return
        self.analysis = analysis
        row = tk.Frame(p, bg=C["paper"])
        row.pack(anchor="w", pady=(16, 8))
        self.v_by = tk.StringVar(value=VIEWS[0][1])
        self.v_m = tk.StringVar(value=METRICS[0][1])
        ttk.Combobox(row, textvariable=self.v_by, values=[v[1] for v in VIEWS], state="readonly", width=10).pack(side="left", padx=(0, 8))
        ttk.Combobox(row, textvariable=self.v_m, values=[m[1] for m in METRICS], state="readonly", width=14).pack(side="left")
        for v in (self.v_by, self.v_m):
            v.trace_add("write", lambda *_: self.render())
        pn = panel(p)
        pn.pack(fill="x")
        self.hint = lab(pn.body, "", "hint")
        self.hint.pack(anchor="w")
        self.chart = ChartFrame(pn.body, size=(9, 5))
        self.chart.pack(fill="both", expand=True, pady=(8, 0))
        lab(pn.body, "CPM＝報價 ÷ 平均觀看 × 1,000，越低越划算。各平台的互動率正常水準不同，跨平台比較時要注意。", "hint").pack(anchor="w", pady=(8, 0))
        t = panel(p)
        t.pack(fill="x", pady=(16, 24))
        lab(t.body, "分組明細", "h3").pack(anchor="w", pady=(0, 4))
        self.table_box = tk.Frame(t.body, bg=C["surface"])
        self.table_box.pack(fill="x")

    def render(self):
        if not self.analysis:
            return
        from .charts import draw_group_bars
        group = dict((b, a) for a, b in VIEWS)[self.v_by.get()]
        col, label, f, asc = next(m for m in METRICS if m[1] == self.v_m.get())
        df = self.analysis.by_group(self.app.state.kols, group)
        clear(self.table_box)
        if df.empty:
            self.hint.configure(text="名單是空的。")
            return
        df = df.sort_values(col, ascending=asc)
        name = (lambda x: PLAT_LABEL.get(x, x)) if group == "platform" else (lambda x: x)
        labels = [name(i) for i in df.index]
        colors = [C.get(i, C["accent"]) for i in df.index] if group == "platform" else None
        draw_group_bars(self.chart.fig, labels, df[col].tolist(), f, colors)
        self.chart.redraw()
        best = labels[0]
        self.title.configure(text=f"{label}{'最低' if asc else '最高'}的是「{best}」：{f(df[col].iloc[0])}" if col != "人數"
                             else f"名單裡「{best}」最多，共 {int(df[col].iloc[0])} 位")
        self.hint.configure(text=f"{'各分類' if group == 'category' else '各平台'}的{label}，"
                                 f"{'由低到高' if asc else '由高到低'}排列（共 {int(df['人數'].sum())} 位 KOL）。")
        rows = [[name(i), int(r["人數"]), pct(r["平均互動率"], 2), f"NT${fmt(r['平均CPM'])}", f"NT${fmt(r['中位數CPM'])}",
                 f"NT${fmt(r['平均報價'])}"] for i, r in df.iterrows()]
        table(self.table_box, ["分組", "人數", "平均互動率", "平均 CPM", "中位數 CPM", "平均報價"], rows,
              num_cols=(1, 2, 3, 4, 5)).pack(anchor="w", fill="x")

