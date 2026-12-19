"""分頁 1：推薦組合。左邊輸入合作條件，右邊即時顯示推薦的 KOL。"""
import json
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core.calibrate import make_campaign_rows
from core.constants import AGES, GOALS, PLAT_LABEL, PLATFORMS
from core.recommend import recommend, totals
from core.scoring import reasons
from core.utils import fmt, fmt_w, js_round, signed_pct, split_tags, today

from .theme import C, F
from .widgets import (ScrollFrame, bullets, clear, empty_box, lab, legend, panel, platform_chip, risk_badge, score_bar,
                      tag_row)

GENDERS = [("all", "不限"), ("female", "女性為主"), ("male", "男性為主")]
AGE_OPTS = [("all", "不限")] + [(a, f"{a} 歲") for a in AGES]


def _num(text, default):
    try:
        v = float(str(text).replace(",", ""))
        return v if math.isfinite(v) and v >= 0 else default
    except ValueError:
        return default


def _clean(x):
    return int(x) if float(x).is_integer() else x


class RecommendTab:
    def __init__(self, app, page):
        self.app = app
        self._filling = False
        self._job = None
        self._excl = set()      # 使用者從推薦名單移除的 KOL id（系統會在預算內遞補）
        self._excl_key = None   # 條件一改，勾選就重設

        page.grid_columnconfigure(1, weight=1)
        page.grid_rowconfigure(0, weight=1)

        # ---- 左：合作條件（深色面板）----
        left = ScrollFrame(page, bg=C["brief_bg"], width=350)
        left.grid(row=0, column=0, sticky="ns", padx=(24, 0), pady=(8, 16))
        left.pack_propagate(False)
        self._build_brief(left.inner)

        # ---- 右：推薦結果 ----
        self.out = ScrollFrame(page)
        self.out.grid(row=0, column=1, sticky="nsew", padx=(24, 12), pady=(8, 0))

    # ---------- 表單 ----------
    def _build_brief(self, p):
        bg, fg, muted = C["brief_bg"], C["brief_fg"], C["brief_muted"]
        p.configure(padx=22, pady=20)
        tk.Label(p, text="合作條件", font=F["h2"], fg=fg, bg=bg).pack(anchor="w")
        tk.Label(p, text="改任何一項，右邊推薦會即時更新。", font=F["hint"], fg=muted, bg=bg).pack(anchor="w", pady=(2, 0))

        self.v = {k: tk.StringVar() for k in ("budget", "kw", "gender", "age", "cvr", "aov", "max", "goal")}
        self.v_plats = {p_: tk.BooleanVar() for p_ in PLATFORMS}
        self.v_risk = tk.BooleanVar()

        def label(parent, text):
            tk.Label(parent, text=text, font=F["small_bold"], fg=muted, bg=bg, anchor="w").pack(fill="x", pady=(14, 5))

        def dark_entry(parent, var, font=None):
            return tk.Entry(parent, textvariable=var, font=font or F["body"], bg=C["brief_field"], fg=fg, insertbackground=fg,
                            relief="flat", highlightthickness=1, highlightbackground=C["brief_line"], highlightcolor=C["accent"])

        label(p, "總預算（新台幣）")
        dark_entry(p, self.v["budget"], F["budget"]).pack(fill="x", ipady=5)

        label(p, "行銷目標")
        seg = tk.Frame(p, bg=C["brief_field"], padx=3, pady=3)
        seg.pack(fill="x")
        self.seg_btns = {}
        for i, (key, g) in enumerate(GOALS.items()):
            b = tk.Label(seg, text=g["label"], font=F["body"], bg=C["brief_field"], fg=muted, pady=6, cursor="hand2")
            b.grid(row=0, column=i, sticky="ew", padx=1)
            seg.grid_columnconfigure(i, weight=1)
            b.bind("<Button-1>", lambda e, k=key: self.v["goal"].set(k))
            self.seg_btns[key] = b

        label(p, "需求關鍵字")
        dark_entry(p, self.v["kw"]).pack(fill="x", ipady=4)
        tk.Label(p, text="用頓號或空格分隔，比對 KOL 的內容標籤。", font=F["small"], fg=muted, bg=bg).pack(anchor="w", pady=(4, 0))

        row = tk.Frame(p, bg=bg)
        row.pack(fill="x")
        row.grid_columnconfigure(0, weight=1, uniform="r")
        row.grid_columnconfigure(1, weight=1, uniform="r")
        for col, (title, var, opts) in enumerate([("目標性別", self.v["gender"], GENDERS), ("目標年齡", self.v["age"], AGE_OPTS)]):
            f = tk.Frame(row, bg=bg)
            f.grid(row=0, column=col, sticky="ew", padx=(0, 6) if col == 0 else (6, 0))
            label(f, title)
            ttk.Combobox(f, textvariable=var, values=[o[1] for o in opts], state="readonly", style="Dark.TCombobox").pack(fill="x")

        label(p, "平台")
        plats = tk.Frame(p, bg=bg)
        plats.pack(fill="x")
        for i, pl in enumerate(PLATFORMS):
            cb = tk.Checkbutton(plats, text=PLAT_LABEL[pl], variable=self.v_plats[pl], font=F["body"], bg=bg, fg=fg,
                                selectcolor=C["brief_field"], activebackground=bg, activeforeground=fg, anchor="w",
                                highlightthickness=1, highlightbackground=C["brief_line"], bd=0, padx=8, pady=5)
            cb.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 4) if i % 2 == 0 else (4, 0), pady=3)
            plats.grid_columnconfigure(i % 2, weight=1, uniform="p")

        row2 = tk.Frame(p, bg=bg)
        row2.pack(fill="x")
        row2.grid_columnconfigure(0, weight=1, uniform="r")
        row2.grid_columnconfigure(1, weight=1, uniform="r")
        for col, (title, key) in enumerate([("預估轉換率（%）", "cvr"), ("平均客單價", "aov")]):
            f = tk.Frame(row2, bg=bg)
            f.grid(row=0, column=col, sticky="ew", padx=(0, 6) if col == 0 else (6, 0))
            label(f, title)
            dark_entry(f, self.v[key]).pack(fill="x", ipady=4)

        label(p, "最多合作幾位")
        dark_entry(p, self.v["max"]).pack(fill="x", ipady=4)

        tk.Checkbutton(p, text="排除高風險帳號（疑似假粉、刷互動）", variable=self.v_risk, font=F["body"], bg=bg, fg=fg,
                       selectcolor=C["brief_field"], activebackground=bg, activeforeground=fg, bd=0,
                       wraplength=280, justify="left").pack(anchor="w", pady=(16, 0))

        for var in list(self.v.values()) + list(self.v_plats.values()) + [self.v_risk]:
            var.trace_add("write", lambda *_: self._changed())

    def _paint_seg(self):
        cur = self.v["goal"].get()
        for k, b in self.seg_btns.items():
            on = k == cur
            b.configure(bg=C["brief_fg"] if on else C["brief_field"], fg=C["ink"] if on else C["brief_muted"],
                        font=F["bold"] if on else F["body"])

    def fill_form(self):
        b = self.app.state.brief
        self._filling = True
        self.v["budget"].set(_clean(b["budget"]))
        self.v["goal"].set(b["goal"])
        self.v["kw"].set(b.get("keywords") or "")
        self.v["gender"].set(dict(GENDERS).get(b["gender"], "不限"))
        self.v["age"].set(dict(AGE_OPTS).get(b["age"], "不限"))
        for pl in PLATFORMS:
            self.v_plats[pl].set(pl in b["platforms"])
        self.v["cvr"].set(_clean(b["cvr"]))
        self.v["aov"].set(_clean(b["aov"]))
        self.v["max"].set(b["max_kol"])
        self.v_risk.set(b["exclude_high"])
        self._filling = False
        self._paint_seg()

    def _changed(self):
        if self._filling:
            return
        self._paint_seg()
        if self._job:
            self.app.root.after_cancel(self._job)
        self._job = self.app.root.after(200, self.read_form)

    def read_form(self):
        self._job = None
        g_rev = {v: k for k, v in GENDERS}
        a_rev = {v: k for k, v in AGE_OPTS}
        self.app.state.brief = {
            "budget": _clean(_num(self.v["budget"].get(), 0)),
            "goal": self.v["goal"].get() or "convert",
            "keywords": self.v["kw"].get(),
            "gender": g_rev.get(self.v["gender"].get(), "all"),
            "age": a_rev.get(self.v["age"].get(), "all"),
            "platforms": [pl for pl in PLATFORMS if self.v_plats[pl].get()],
            "cvr": _clean(_num(self.v["cvr"].get(), 2)),
            "aov": _clean(_num(self.v["aov"].get(), 0)),
            "max_kol": max(1, js_round(_num(self.v["max"].get(), 6))),
            "exclude_high": self.v_risk.get(),
        }
        self.app.persist()
        self.render()
        self.app.tabs["ranking"].render()

    # ---------- 結果 ----------
    def render(self):
        st, br = self.app.state, self.app.state.brief
        out = self.out.inner
        clear(out)
        if not br["platforms"]:
            empty_box(out, "至少勾選一個平台，才能開始推薦。").pack(fill="x", pady=(0, 16))
            return
        key = json.dumps(br, sort_keys=True, ensure_ascii=False)
        if key != self._excl_key:
            self._excl_key, self._excl = key, set()
        r = recommend(st.kols, br, st.calib, self._excl)
        t = totals(r["picked"])

        # 摘要列
        sm = tk.Frame(out, bg=C["line"])
        sm.pack(fill="x")
        cells = [("預計花費", "NT$" + fmt_w(t["cost"]), None), ("預期曝光", fmt_w(t["imp"]), None),
                 ("預期點擊", fmt_w(t["clicks"]), None), ("預期轉換", f"{fmt(t['conv'])} 筆", None),
                 ("預估 ROI", signed_pct(t["roi"]) if t["cost"] else "—", C["good"] if t["roi"] >= 0 else C["bad"])]
        for i, (k, v, color) in enumerate(cells):
            c = tk.Frame(sm, bg=C["surface"], padx=18, pady=14)
            c.grid(row=0, column=i, sticky="nsew", padx=(1 if i == 0 else 0, 1), pady=1)
            sm.grid_columnconfigure(i, weight=1, uniform="s")
            lab(c, k, "small").pack(anchor="w")
            lab(c, v, "num_xl", fg=color or C["ink"]).pack(anchor="w", pady=(2, 0))

        if not r["picked"]:
            empty_box(out, "目前條件下沒有適合的 KOL。可以試著提高預算、多勾幾個平台，或換用其他需求關鍵字。").pack(fill="x", pady=(20, 0))
            self._removed_box(out, r)
            return

        head = tk.Frame(out, bg=C["paper"])
        head.pack(fill="x", pady=(28, 10))
        hl = tk.Frame(head, bg=C["paper"])
        hl.pack(side="left")
        lab(hl, f"推薦 {len(r['picked'])} 位 KOL", "h2").pack(anchor="w")
        lab(hl, f"以「{GOALS[br['goal']]['label']}」為目標排序，剩餘預算 NT${fmt(r['left'])}。\n"
                "取消勾選就會移除，其他人不動；空出來的預算會自動遞補下一位，付不起就不補。", "hint", wrap=520).pack(anchor="w")
        legend(head).pack(side="right", anchor="s")

        for e in r["picked"]:
            self._pick_card(out, e, br, e.get("refill", False))

        self._removed_box(out, r)

        if r["risky_out"]:
            names = "、".join(x["k"]["name"] for x in r["risky_out"])
            lab(out, f"已排除 {len(r['risky_out'])} 位高風險帳號：{names}。到「KOL 排名」可以看原因。", "hint", wrap=860).pack(anchor="w", pady=(8, 0))

        # 存成專案
        sp = panel(out)
        sp.pack(fill="x", pady=(20, 24))
        b = sp.body
        lab(b, "存成專案，或匯出提案報告", "h3").pack(anchor="w")
        lab(b, "存成專案後，到「結案回填」輸入實際成效，系統會比較預測和實際的差距。"
               "匯出 Excel 會產生摘要、推薦名單（附推薦理由）、全部 KOL 評分三個工作表，可以直接給品牌看。", "hint", wrap=820).pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        default = f"{(split_tags(br['keywords']) or ['KOL'])[0]}｜{GOALS[br['goal']]['label']}專案 {today()}"
        name_var = tk.StringVar(value=default)
        ttk.Entry(row, textvariable=name_var, width=36).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="儲存專案", style="Primary.TButton",
                   command=lambda: self._save_campaign(name_var.get(), r["picked"], br)).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="匯出 Excel 提案報告", command=lambda: self._export(name_var.get(), r, br)).pack(side="left")

    def _toggle(self, kid, on):
        if on:
            self._excl.discard(kid)
        else:
            self._excl.add(kid)
        self.render()

    def _removed_box(self, out, r):
        """被使用者移除的人列在這裡，可以加回去。"""
        if not r["removed"]:
            return
        box = tk.Frame(out, bg=C["paper"])
        box.pack(fill="x", pady=(8, 0))
        lab(box, f"你移除的 {len(r['removed'])} 位（不會存進專案和 Excel）", "small_bold").pack(anchor="w", pady=(0, 4))
        for e in r["removed"]:
            row = tk.Frame(box, bg=C["paper"])
            row.pack(anchor="w", pady=2)
            lab(row, f"{e['k']['name']}　{PLAT_LABEL.get(e['k']['platform'], e['k']['platform'])}　報價 NT${fmt(e['k']['price'])}",
                "hint").pack(side="left", padx=(0, 10))
            ttk.Button(row, text="加回", command=lambda kid=e["k"]["id"]: self._toggle(kid, True)).pack(side="left")

    def _pick_card(self, out, e, br, new=False):
        rs = reasons(e, br)
        card = panel(out, pad=20)
        card.pack(fill="x", pady=(0, 12))
        b = card.body
        b.grid_columnconfigure(0, weight=11, uniform="c")
        b.grid_columnconfigure(1, weight=10, uniform="c")
        left = tk.Frame(b, bg=C["surface"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 24))
        right = tk.Frame(b, bg=C["surface"])
        right.grid(row=0, column=1, sticky="nsew")

        who = tk.Frame(left, bg=C["surface"])
        who.pack(anchor="w")
        v = tk.BooleanVar(value=True)
        ttk.Checkbutton(who, variable=v, command=lambda: self._toggle(e["k"]["id"], v.get())).pack(side="left", padx=(0, 6))
        lab(who, e["k"]["name"], "name").pack(side="left", padx=(0, 10))
        platform_chip(who, e["k"]["platform"]).pack(side="left", padx=(0, 10))
        risk_badge(who, e["m"]["level"]).pack(side="left")
        if new:
            lab(who, "遞補", "small_bold", fg=C["good"]).pack(side="left", padx=(10, 0))
        tag_row(left, e).pack(anchor="w", pady=(4, 0))
        line = tk.Frame(left, bg=C["surface"])
        line.pack(anchor="w", pady=(4, 0))
        lab(line, f"@{e['k']['handle']}　粉絲 {fmt_w(e['k']['followers'])}　報價 ", "hint").pack(side="left")
        lab(line, f"NT${fmt(e['k']['price'])}", "bold").pack(side="left")

        sc = tk.Frame(left, bg=C["surface"])
        sc.pack(anchor="w", fill="x", pady=(10, 0))
        lab(sc, str(js_round(e["total"])), "num_xxl", width=3).pack(side="left", padx=(0, 12))
        score_bar(sc, e, width=300, height=20).pack(side="left")
        bullets(left, rs["good"], rs["bad"], wrap=430).pack(anchor="w", pady=(8, 0))

        p = e["p"]
        kpis = [("預期曝光", fmt_w(p["imp"]), None), ("預期點擊", fmt_w(p["clicks"]), None), ("預期轉換", fmt(p["conv"]), None),
                ("預估 ROI", signed_pct(p["roi"]), C["good"] if p["roi"] >= 0 else C["bad"])]
        for i, (k, v, color) in enumerate(kpis):
            f = tk.Frame(right, bg=C["surface"])
            f.grid(row=0, column=i, sticky="nw", padx=(0, 14))
            right.grid_columnconfigure(i, weight=1, uniform="k")
            lab(f, k, "small").pack(anchor="w")
            lab(f, v, "num_xl", fg=color or C["ink"]).pack(anchor="w")

    def _export(self, name, r, br):
        if not r["picked"]:
            messagebox.showinfo("名單是空的", "推薦名單裡沒有人，沒辦法匯出提案報告。")
            return
        try:
            from core.report import export_excel
        except ImportError as e:
            messagebox.showerror("缺少套件", f"匯出 Excel 需要 pandas 和 openpyxl，請先執行 pip install -r requirements.txt（缺少：{e.name}）")
            return
        name = name.strip() or "KOL 合作提案"
        path = filedialog.asksaveasfilename(initialfile=name + ".xlsx", defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            export_excel(r, br, path, name)
        except PermissionError:
            messagebox.showerror("匯出失敗", "寫不進這個檔案，請先關掉已經開啟的同名 Excel 再試一次。")
            return
        self.app.toast("已匯出 " + path)

    def _save_campaign(self, name, picked, br):
        if not picked:
            messagebox.showinfo("名單是空的", "推薦名單裡沒有人，沒辦法存成專案。")
            return
        name = name.strip() or ("未命名專案 " + today())
        self.app.state.campaigns.extend(make_campaign_rows(name, picked, br))
        self.app.persist()
        self.app.tabs["review"].render()
        self.app.tabs["data"].render()
        self.app.toast(f"已儲存專案「{name}」")
