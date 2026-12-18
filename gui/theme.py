"""顏色、字型、ttk 樣式。顏色跟網頁版相同。"""
import tkinter as tk
from tkinter import font as tkfont, ttk

C = {
    "paper": "#F3F4F6", "surface": "#FFFFFF", "sunk": "#E9EBEF", "ink": "#1B1F27", "muted": "#5D6470", "line": "#DDE0E6",
    "accent": "#2346C4", "accent_ink": "#FFFFFF", "accent_soft": "#E6EBFA", "accent_dark": "#1E3CA8",
    "fit": "#2346C4", "er": "#D69A2D", "reach": "#1C8C9C", "cost": "#A3A9B4", "pen": "#C2413A",
    "good": "#1D7F55", "warn": "#A8690F", "bad": "#C2413A",
    "good_soft": "#DDF2E8", "warn_soft": "#FBEBD2", "bad_soft": "#F8DEDC",
    "IG": "#C13584", "YouTube": "#D92B2B", "TikTok": "#0A8F95", "X": "#2A2F3A",
    # 左邊「合作條件」深色面板
    "brief_bg": "#1B1F27", "brief_fg": "#F3F4F6", "brief_muted": "#B5BAC3", "brief_field": "#2A2E36", "brief_line": "#3C414B",
}

F = {}


def _pick_family(root):
    have = set(tkfont.families(root))
    for fam in ("Microsoft JhengHei UI", "Microsoft JhengHei", "PingFang TC", "Noto Sans CJK TC", "Noto Sans TC",
                "Heiti TC", "Source Han Sans TC", "WenQuanYi Micro Hei"):
        if fam in have:
            return fam
    return tkfont.nametofont("TkDefaultFont").actual()["family"]


def setup(root):
    fam = _pick_family(root)
    F.update({
        "body": (fam, 11), "bold": (fam, 11, "bold"), "small": (fam, 9), "small_bold": (fam, 9, "bold"),
        "hint": (fam, 10), "h1": (fam, 18, "bold"), "h2": (fam, 15, "bold"), "h3": (fam, 12, "bold"),
        "name": (fam, 12, "bold"), "num": (fam, 12), "num_l": (fam, 14), "num_xl": (fam, 18), "num_xxl": (fam, 24),
        "budget": (fam, 18),
    })
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(name).configure(family=fam, size=11)
        except tk.TclError:
            pass
    root.configure(bg=C["paper"])
    root.option_add("*Font", F["body"])
    root.option_add("*TCombobox*Listbox.font", F["body"])

    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=C["paper"], foreground=C["ink"], font=F["body"], bordercolor=C["line"],
                lightcolor=C["surface"], darkcolor=C["line"], troughcolor=C["sunk"], focuscolor=C["accent"])
    # 分頁
    s.configure("TNotebook", background=C["paper"], borderwidth=0, tabmargins=(20, 8, 20, 0))
    s.configure("TNotebook.Tab", background=C["paper"], foreground=C["muted"], padding=(16, 10), borderwidth=0, font=F["bold"])
    s.map("TNotebook.Tab", background=[("selected", C["paper"])], foreground=[("selected", C["ink"])],
          expand=[("selected", (0, 0, 0, 0))])
    s.layout("TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    # 按鈕
    s.configure("TButton", background=C["surface"], foreground=C["ink"], bordercolor="#C9CDD5", lightcolor=C["surface"],
                darkcolor=C["surface"], padding=(14, 6), relief="solid", borderwidth=1, font=F["bold"])
    s.map("TButton", background=[("disabled", C["paper"]), ("active", C["sunk"])], foreground=[("disabled", C["cost"])])
    s.configure("Primary.TButton", background=C["accent"], foreground=C["accent_ink"], bordercolor=C["accent"],
                lightcolor=C["accent"], darkcolor=C["accent"])
    s.map("Primary.TButton", background=[("disabled", "#9AA8DE"), ("active", C["accent_dark"])], foreground=[("disabled", "#EEF1FB")])
    s.configure("Danger.TButton", foreground=C["bad"])
    s.configure("Small.TButton", padding=(10, 3), font=F["small_bold"])
    s.configure("SmallDanger.TButton", padding=(10, 3), font=F["small_bold"], foreground=C["bad"])
    s.configure("SmallPrimary.TButton", padding=(10, 3), font=F["small_bold"], background=C["accent"], foreground=C["accent_ink"],
                bordercolor=C["accent"], lightcolor=C["accent"], darkcolor=C["accent"])
    s.map("SmallPrimary.TButton", background=[("active", C["accent_dark"])])
    # 輸入框
    s.configure("TEntry", fieldbackground=C["surface"], bordercolor=C["line"], padding=6)
    s.configure("TCombobox", fieldbackground=C["surface"], background=C["surface"], bordercolor=C["line"], padding=5, arrowcolor=C["muted"])
    s.map("TCombobox", fieldbackground=[("readonly", C["surface"])], selectbackground=[("readonly", C["surface"])],
          selectforeground=[("readonly", C["ink"])])
    s.configure("Dark.TCombobox", fieldbackground=C["brief_field"], background=C["brief_field"], foreground=C["brief_fg"],
                bordercolor=C["brief_line"], arrowcolor=C["brief_fg"], lightcolor=C["brief_field"], darkcolor=C["brief_field"])
    s.map("Dark.TCombobox", fieldbackground=[("readonly", C["brief_field"])], foreground=[("readonly", C["brief_fg"])],
          selectbackground=[("readonly", C["brief_field"])], selectforeground=[("readonly", C["brief_fg"])])
    s.configure("TCheckbutton", background=C["surface"])
    s.configure("TRadiobutton", background=C["surface"])
    s.configure("Paper.TCheckbutton", background=C["paper"])
    # 表格
    s.configure("Treeview", background=C["surface"], fieldbackground=C["surface"], foreground=C["ink"], rowheight=30,
                bordercolor=C["line"], font=F["hint"])
    s.configure("Treeview.Heading", background=C["surface"], foreground=C["muted"], font=F["small_bold"], relief="flat", padding=(6, 6))
    s.map("Treeview", background=[("selected", C["accent_soft"])], foreground=[("selected", C["ink"])])
    s.map("Treeview.Heading", background=[("active", C["sunk"])])
    # 進度條
    s.configure("Horizontal.TProgressbar", troughcolor=C["sunk"], background=C["accent"], bordercolor=C["sunk"],
                lightcolor=C["accent"], darkcolor=C["accent"], thickness=5)
    s.configure("Vertical.TScrollbar", background=C["paper"], troughcolor=C["paper"], bordercolor=C["paper"], arrowcolor=C["muted"])
    return s
