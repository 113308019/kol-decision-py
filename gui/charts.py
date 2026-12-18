"""把 matplotlib 圖表放進 tkinter 視窗（資料分析、機器學習分頁用）。"""
import tkinter as tk

import matplotlib

matplotlib.use("TkAgg")
from matplotlib import rcParams  # noqa: E402
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from .theme import C  # noqa: E402

# 中文字型：Windows、Mac、Linux 依序找
rcParams["font.sans-serif"] = ["Microsoft JhengHei", "PingFang TC", "Heiti TC", "Noto Sans CJK TC", "Noto Sans TC",
                               "WenQuanYi Micro Hei", "Arial Unicode MS", "DejaVu Sans"]
rcParams["font.family"] = "sans-serif"
rcParams["axes.unicode_minus"] = False

PLAT_COLOR = {"IG": C["IG"], "YouTube": C["YouTube"], "TikTok": C["TikTok"], "X": C["X"]}


class ChartFrame(tk.Frame):
    """一張 matplotlib 圖。用 self.fig 畫，畫完呼叫 redraw()。"""

    def __init__(self, parent, size=(6, 4)):
        super().__init__(parent, bg=C["surface"])
        self.fig = Figure(figsize=size, dpi=100, facecolor=C["surface"])
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def redraw(self):
        self.fig.tight_layout()
        self.canvas.draw_idle()


def _clean(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(C["line"])
    ax.tick_params(colors=C["muted"], labelsize=9)
    ax.set_facecolor(C["surface"])


def draw_group_bars(fig, labels, values, fmt, colors=None, title=""):
    """橫向長條圖，第一名在最上面。"""
    fig.clear()
    ax = fig.add_subplot(111)
    ys = list(range(len(labels)))[::-1]
    ax.barh(ys, values, color=colors or C["accent"], height=0.62)
    ax.set_yticks(ys, labels)
    for y, v in zip(ys, values):
        ax.text(v, y, " " + fmt(v), va="center", fontsize=9, color=C["ink"])
    ax.set_xlim(0, max(values) * 1.18 if values else 1)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    if title:
        ax.set_title(title, loc="left", fontsize=11, color=C["ink"])
    _clean(ax)


def draw_pred_scatter(fig, y_true, y_pred, platforms, title):
    """預測值 vs 實際值（對數座標），點越靠近斜線越準。"""
    fig.clear()
    ax = fig.add_subplot(111)
    for p in PLAT_COLOR:
        xs = [a for a, q in zip(y_true, platforms) if q == p]
        ys = [b for b, q in zip(y_pred, platforms) if q == p]
        if xs:
            ax.scatter(xs, ys, s=42, color=PLAT_COLOR[p], label={"IG": "Instagram"}.get(p, p), alpha=0.9)
    lo, hi = min(y_true + y_pred) * 0.7, max(y_true + y_pred) * 1.4
    ax.plot([lo, hi], [lo, hi], color=C["cost"], linestyle="--", linewidth=1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("實際", color=C["muted"])
    ax.set_ylabel("模型預測", color=C["muted"])
    ax.set_title(title, loc="left", fontsize=11, color=C["ink"])
    ax.legend(frameon=False, fontsize=9)
    _clean(ax)
