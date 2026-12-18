"""共用的畫面元件：可捲動區塊、卡片、標籤、分數條、表格。"""
import tkinter as tk
from tkinter import ttk

from core.constants import PARTS, PART_LABEL, PLAT_LABEL, RISK_LABEL

from .theme import C, F

_SCROLL_SKIP = (ttk.Treeview, tk.Text, tk.Listbox)


class ScrollFrame(tk.Frame):
    """可以上下捲動的區塊，內容放在 self.inner。"""
    _active = None

    def __init__(self, parent, bg=None, **kw):
        bg = bg or C["paper"]
        super().__init__(parent, bg=bg, **kw)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", self._enter)
        top = self.winfo_toplevel()
        if not getattr(top, "_wheel_bound", False):
            top.bind_all("<MouseWheel>", ScrollFrame._wheel, add="+")
            top.bind_all("<Button-4>", ScrollFrame._wheel, add="+")
            top.bind_all("<Button-5>", ScrollFrame._wheel, add="+")
            top._wheel_bound = True

    def _enter(self, _e):
        ScrollFrame._active = self

    @staticmethod
    def _wheel(e):
        sf = ScrollFrame._active
        if not sf or not sf.winfo_exists() or not sf.winfo_viewable():
            return
        if isinstance(e.widget, _SCROLL_SKIP):
            return
        if e.num == 4:
            step = -3
        elif e.num == 5:
            step = 3
        else:
            step = -int(e.delta / 120) * 3 if abs(e.delta) >= 120 else -e.delta
        if sf.canvas.yview() != (0.0, 1.0):
            sf.canvas.yview_scroll(step, "units")

    def to_top(self):
        self.canvas.yview_moveto(0)


def frame(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or parent.cget("bg"), **kw)


def panel(parent, pad=20, bg=None):
    """白底、細框的卡片。回傳外框；內容放在 .body。"""
    outer = tk.Frame(parent, bg=C["line"])
    body = tk.Frame(outer, bg=bg or C["surface"], padx=pad, pady=pad)
    body.pack(fill="both", expand=True, padx=1, pady=1)
    outer.body = body
    return outer


def lab(parent, text="", kind="body", fg=None, bg=None, wrap=0, anchor="w", justify="left", **kw):
    fonts = {"body": F["body"], "bold": F["bold"], "hint": F["hint"], "small": F["small"], "h1": F["h1"], "h2": F["h2"],
             "h3": F["h3"], "name": F["name"], "num": F["num"], "num_l": F["num_l"], "num_xl": F["num_xl"], "num_xxl": F["num_xxl"],
             "small_bold": F["small_bold"]}
    color = fg or (C["muted"] if kind in ("hint", "small") else C["ink"])
    return tk.Label(parent, text=text, font=fonts[kind], fg=color, bg=bg or parent.cget("bg"), wraplength=wrap,
                    anchor=anchor, justify=justify, **kw)


def platform_chip(parent, platform, bg=None):
    """平台小圓點 + 名稱。"""
    bg = bg or parent.cget("bg")
    f = tk.Frame(parent, bg=bg)
    cv = tk.Canvas(f, width=10, height=10, bg=bg, highlightthickness=0)
    cv.create_oval(1, 1, 9, 9, fill=C.get(platform, C["muted"]), outline="")
    cv.pack(side="left", padx=(0, 4))
    tk.Label(f, text=PLAT_LABEL.get(platform, platform), font=F["small_bold"], fg=C["muted"], bg=bg).pack(side="left")
    return f


def tag(parent, text, hit=False, kind=None):
    """小標籤。kind 可以是 'mid'、'high'、'done'、'todo'。"""
    if kind == "mid" or kind == "todo":
        fg, bg = C["warn"], C["warn_soft"]
    elif kind == "high":
        fg, bg = C["bad"], C["bad_soft"]
    elif kind == "done":
        fg, bg = C["good"], C["good_soft"]
    elif hit:
        fg, bg = C["accent"], C["accent_soft"]
    else:
        fg, bg = C["muted"], C["sunk"]
    return tk.Label(parent, text=text, font=F["small_bold"] if (hit or kind) else F["small"], fg=fg, bg=bg, padx=6, pady=0)


def risk_badge(parent, level):
    if level == "low":
        return tk.Label(parent, text=RISK_LABEL[level], font=F["small_bold"], fg=C["muted"], bg=parent.cget("bg"))
    return tag(parent, RISK_LABEL[level], kind=level)


def tag_row(parent, e, n=5):
    """KOL 的內容標籤，符合需求關鍵字的排前面、藍色。"""
    from core.scoring import term_hit
    hits = [x.lower() for x in e["f"]["matched"]]
    is_hit = lambda t: any(term_hit(t.lower(), q) for q in hits)
    tags = sorted(e["k"].get("tags") or [], key=lambda t: not is_hit(t))[:n]
    f = tk.Frame(parent, bg=parent.cget("bg"))
    for t in tags:
        tag(f, t, hit=is_hit(t)).pack(side="left", padx=(0, 4))
    return f


def score_bar(parent, e, width=320, height=12):
    """四面向分數條（契合度、互動品質、觸及效率、成本效益）＋ 風險扣分斜線。"""
    bg = parent.cget("bg")
    cv = tk.Canvas(parent, width=width, height=height, bg=bg, highlightthickness=0)
    cv.create_rectangle(0, 0, width, height, fill=C["sunk"], outline="")
    x = 0
    for i, k in enumerate(PARTS):
        w = e["parts"][k] / 100 * width
        if w > 0:
            cv.create_rectangle(x, 0, x + w, height, fill=C[k], outline="")
            if i > 0:
                cv.create_line(x, 0, x, height, fill=C["surface"], width=2)
        x += w
    if e["penalty"] > 0.05:
        s = e["total"] / 100 * width
        end = min(width, s + e["penalty"] / 100 * width)
        hatch(cv, s, end, height, C["pen"])
        cv.create_line(s + 1, 0, s + 1, height, fill=C["pen"], width=2)
    return cv


def hatch(cv, s, e, h, color):
    x0 = s - h
    while x0 < e:
        xa, xb = max(x0, s), min(x0 + h, e)
        if xa < xb:
            cv.create_line(xa, h - (xa - x0), xb, h - (xb - x0), fill=color, width=1.5)
        x0 += 5


def legend(parent):
    f = tk.Frame(parent, bg=parent.cget("bg"))
    for k in PARTS:
        cv = tk.Canvas(f, width=10, height=10, bg=f.cget("bg"), highlightthickness=0)
        cv.create_rectangle(1, 1, 9, 9, fill=C[k], outline="")
        cv.pack(side="left", padx=(0, 4))
        tk.Label(f, text=PART_LABEL[k], font=F["small"], fg=C["muted"], bg=f.cget("bg")).pack(side="left", padx=(0, 14))
    cv = tk.Canvas(f, width=10, height=10, bg=f.cget("bg"), highlightthickness=0)
    cv.create_rectangle(1, 1, 9, 9, outline=C["pen"])
    hatch(cv, 1, 9, 10, C["pen"])
    cv.pack(side="left", padx=(0, 4))
    tk.Label(f, text="風險扣分", font=F["small"], fg=C["muted"], bg=f.cget("bg")).pack(side="left")
    return f


def bullets(parent, good, bad, wrap=420):
    f = tk.Frame(parent, bg=parent.cget("bg"))
    for text, color in [(t, C["muted"]) for t in good] + [(t, C["bad"]) for t in bad]:
        row = tk.Frame(f, bg=f.cget("bg"))
        tk.Label(row, text="●", font=F["small"], fg=color, bg=f.cget("bg")).pack(side="left", anchor="n", padx=(2, 6), pady=(2, 0))
        tk.Label(row, text=text, font=F["hint"], fg=C["ink"], bg=f.cget("bg"), wraplength=wrap, justify="left", anchor="w").pack(side="left", fill="x")
        row.pack(fill="x", pady=1)
    return f


def table(parent, headers, rows, num_cols=(), widths=None):
    """簡單表格。rows 的每格可以是文字，或 (文字, {'bold':True,'fg':顏色}) ，或是 callable(父元件) 產生元件。"""
    bg = parent.cget("bg")
    t = tk.Frame(parent, bg=bg)
    for j, h in enumerate(headers):
        tk.Label(t, text=h, font=F["small_bold"], fg=C["muted"], bg=bg, anchor="e" if j in num_cols else "w",
                 padx=8, pady=5).grid(row=0, column=j, sticky="ew")
    for i, r in enumerate(rows):
        tk.Frame(t, bg=C["line"], height=1).grid(row=2 * i + 1, column=0, columnspan=len(headers), sticky="ew")
        for j, cell in enumerate(r):
            if callable(cell):
                w = cell(t)
                w.grid(row=2 * i + 2, column=j, sticky="w", padx=8, pady=3)
                continue
            opts = {}
            if isinstance(cell, tuple):
                cell, opts = cell
            tk.Label(t, text=str(cell), font=F["bold"] if opts.get("bold") else F["hint"], fg=opts.get("fg", C["ink"]), bg=bg,
                     anchor="e" if j in num_cols else "w", padx=8, pady=5,
                     wraplength=opts.get("wrap", 0), justify="left").grid(row=2 * i + 2, column=j, sticky="ew")
    if widths:
        for j, w in enumerate(widths):
            if w:
                t.grid_columnconfigure(j, minsize=w)
    return t


class Collapsible(tk.Frame):
    """點標題展開／收合。"""

    def __init__(self, parent, title, bg=None):
        bg = bg or parent.cget("bg")
        super().__init__(parent, bg=bg)
        self.title = title
        self.open = False
        self.head = tk.Label(self, text="▸ " + title, font=F["hint"], fg=C["muted"], bg=bg, cursor="hand2", anchor="w")
        self.head.pack(fill="x")
        self.head.bind("<Button-1>", lambda e: self.toggle())
        self.body = tk.Frame(self, bg=bg)

    def toggle(self):
        self.open = not self.open
        self.head.configure(text=("▾ " if self.open else "▸ ") + self.title)
        if self.open:
            self.body.pack(fill="x", pady=(6, 0))
        else:
            self.body.pack_forget()


def entry(parent, var, width=20, show=None):
    return ttk.Entry(parent, textvariable=var, width=width, show=show or "")


def field(parent, label_text, widget_fn, bg=None):
    """標籤在上、輸入框在下。"""
    f = tk.Frame(parent, bg=bg or parent.cget("bg"))
    tk.Label(f, text=label_text, font=F["small_bold"], fg=C["muted"], bg=f.cget("bg"), anchor="w").pack(fill="x", pady=(0, 3))
    w = widget_fn(f)
    w.pack(fill="x")
    return f


def empty_box(parent, text):
    outer = tk.Frame(parent, bg=C["line"])
    body = tk.Frame(outer, bg=C["surface"], padx=24, pady=28)
    body.pack(fill="both", expand=True, padx=1, pady=1)
    tk.Label(body, text=text, font=F["body"], fg=C["muted"], bg=C["surface"], wraplength=640).pack()
    outer.body = body
    return outer


def clear(w):
    for c in w.winfo_children():
        c.destroy()


def bind_tree(widget, event, fn):
    """把事件綁到元件和它底下所有子元件（讓整列都可以點）。"""
    widget.bind(event, fn)
    for c in widget.winfo_children():
        bind_tree(c, event, fn)
