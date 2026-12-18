"""分頁 3：結案回填。輸入實際成效，比較預測與實際，再用結果校正模型。"""
import tkinter as tk
from tkinter import messagebox, ttk

from core.calibrate import apply_calibration, blended, calib_targets, demo_campaigns, error_ratio, mape
from core.constants import PLAT_LABEL, PLATFORMS
from core.utils import fmt, fmt_w, js_round, signed_pct, to_num

from .theme import C, F
from .widgets import ScrollFrame, clear, empty_box, lab, panel, platform_chip, table, tag


def _err_label(parent, pred, act):
    e = error_ratio(pred, act)
    if e is None:
        return None
    a = abs(e)
    color = C["good"] if a <= 0.2 else C["warn"] if a <= 0.5 else C["bad"]
    return tk.Label(parent, text=f"{'+' if e >= 0 else '−'}{js_round(a * 100)}%", font=F["small_bold"], fg=color,
                    bg=parent.cget("bg"))


class ReviewTab:
    def __init__(self, app, page):
        self.app = app
        self.editing = set()
        self.sf = ScrollFrame(page)
        self.sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))

    def render(self):
        st = self.app.state
        out = self.sf.inner
        clear(out)
        lab(out, "結案回填", "h2").pack(anchor="w")
        if not st.campaigns:
            box = empty_box(out, "還沒有任何專案。先到「推薦組合」把一組 KOL 存成專案，或載入範例資料看看這頁怎麼運作。")
            box.pack(fill="x", pady=(16, 0))
            row = tk.Frame(box.body, bg=C["surface"])
            row.pack(pady=(12, 0))
            ttk.Button(row, text="去推薦組合", style="Primary.TButton", command=lambda: self.app.go("recommend")).pack(side="left", padx=4)
            ttk.Button(row, text="載入範例結案資料", command=self._load_demo).pack(side="left", padx=4)
            return
        lab(out, "輸入每位 KOL 的實際成效，比較預測與實際，再用結果校正模型。", "hint").pack(anchor="w", pady=(0, 16))

        cols = tk.Frame(out, bg=C["paper"])
        cols.pack(fill="x", pady=(0, 24))
        cols.grid_columnconfigure(0, weight=16, uniform="c")
        cols.grid_columnconfigure(1, weight=10, uniform="c")
        left = tk.Frame(cols, bg=C["paper"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 20))
        right = tk.Frame(cols, bg=C["paper"])
        right.grid(row=0, column=1, sticky="nsew")

        groups = {}
        for c in st.campaigns:
            groups.setdefault(c["cid"], {"name": c["campaign"], "date": c["date"], "rows": []})["rows"].append(c)
        for cid, g in groups.items():
            self._campaign(left, cid, g)
        self._right(right)

    # ---------- 左：每個專案 ----------
    def _campaign(self, parent, cid, g):
        outer = tk.Frame(parent, bg=C["line"])
        outer.pack(fill="x", pady=(0, 16))
        box = tk.Frame(outer, bg=C["surface"])
        box.pack(fill="x", padx=1, pady=1)
        head = tk.Frame(box, bg=C["sunk"], padx=20, pady=10)
        head.pack(fill="x")
        done = sum(1 for c in g["rows"] if c.get("actual"))
        lab(head, g["name"], "bold").pack(side="left")
        lab(head, f"  {g['date']}　{done}/{len(g['rows'])} 位已回填", "hint").pack(side="left")
        ttk.Button(head, text="刪除專案", style="SmallDanger.TButton", command=lambda: self._delete(cid)).pack(side="right")
        for i, c in enumerate(g["rows"]):
            if i:
                tk.Frame(box, bg=C["line"], height=1).pack(fill="x")
            self._row(box, c)

    def _row(self, box, c):
        r = tk.Frame(box, bg=C["surface"], padx=20, pady=14)
        r.pack(fill="x")
        a = c.get("actual") if c["id"] not in self.editing else None
        who = tk.Frame(r, bg=C["surface"])
        who.pack(anchor="w")
        lab(who, c["kol_name"], "bold").pack(side="left", padx=(0, 10))
        platform_chip(who, c["platform"]).pack(side="left", padx=(0, 10))
        tag(who, "已回填" if a else "待回填", kind="done" if a else "todo").pack(side="left", padx=(0, 10))
        lab(who, f"花費 NT${fmt(c['cost'])}", "hint").pack(side="left")

        grid = tk.Frame(r, bg=C["surface"])
        grid.pack(fill="x", pady=(8, 0))
        for i, (title, key, f) in enumerate([("曝光（預測 → 實際）", "imp", fmt_w), ("點擊", "clicks", fmt_w), ("轉換", "conv", fmt)]):
            cell = tk.Frame(grid, bg=C["surface"])
            cell.grid(row=0, column=i, sticky="w")
            grid.grid_columnconfigure(i, weight=1, uniform="g")
            lab(cell, title, "small").pack(anchor="w")
            v = tk.Frame(cell, bg=C["surface"])
            v.pack(anchor="w")
            lab(v, f(c["pred"][key]), "bold").pack(side="left")
            if a:
                lab(v, " → ", "hint").pack(side="left")
                lab(v, f(a[key]), "bold").pack(side="left")
                badge = _err_label(v, c["pred"][key], a[key])
                if badge:
                    badge.pack(side="left", padx=(8, 0))

        if a:
            line = tk.Frame(r, bg=C["surface"])
            line.pack(anchor="w", pady=(8, 0))
            roi = (a["revenue"] - c["cost"]) / c["cost"] if a["revenue"] >= 0 and c["cost"] else None
            lab(line, f"實際 ROI {signed_pct(roi) if roi is not None else '—'}", "hint").pack(side="left", padx=(0, 10))
            ttk.Button(line, text="修改", style="Small.TButton", command=lambda: self._edit(c["id"])).pack(side="left")
        else:
            self._fill_form(r, c)

    def _fill_form(self, parent, c):
        prev = c.get("actual") or {}
        f = tk.Frame(parent, bg=C["surface"])
        f.pack(fill="x", pady=(12, 0))
        vars_ = {}
        for i, (key, title) in enumerate([("imp", "實際曝光"), ("clicks", "實際點擊"), ("conv", "實際轉換"), ("revenue", "營收（可留空）")]):
            cell = tk.Frame(f, bg=C["surface"])
            cell.grid(row=0, column=i, sticky="ew", padx=(0, 8))
            f.grid_columnconfigure(i, weight=1, uniform="f")
            lab(cell, title, "small").pack(anchor="w")
            v = tk.StringVar(value="" if prev.get(key) is None else str(prev.get(key)))
            ttk.Entry(cell, textvariable=v, width=10).pack(fill="x")
            vars_[key] = v
        btns = tk.Frame(f, bg=C["surface"])
        btns.grid(row=0, column=4, sticky="s")
        ttk.Button(btns, text="儲存", style="SmallPrimary.TButton", command=lambda: self._save(c, vars_)).pack(side="left")
        if c["id"] in self.editing:
            ttk.Button(btns, text="取消", style="Small.TButton", command=lambda: self._cancel(c["id"])).pack(side="left", padx=(6, 0))

    # ---------- 右：誤差與校正 ----------
    def _right(self, right):
        st = self.app.state
        filled = [c for c in st.campaigns if c.get("actual")]
        t = calib_targets(st.campaigns)

        p1 = panel(right)
        p1.pack(fill="x")
        b = p1.body
        lab(b, "預測誤差", "h3").pack(anchor="w")
        if filled:
            lab(b, f"已回填 {len(filled)} 筆。平均絕對誤差（越低越準）：", "hint").pack(anchor="w")
            g = tk.Frame(b, bg=C["surface"])
            g.pack(fill="x", pady=(8, 0))
            for i, (title, key) in enumerate([("曝光", "imp"), ("點擊", "clicks"), ("轉換", "conv")]):
                v = mape(filled, key)
                cell = tk.Frame(g, bg=C["surface"])
                cell.grid(row=0, column=i, sticky="w")
                g.grid_columnconfigure(i, weight=1, uniform="m")
                lab(cell, title, "small").pack(anchor="w")
                lab(cell, "—" if v is None else f"{js_round(v * 100)}%", "num_xxl").pack(anchor="w")
            leg = tk.Frame(b, bg=C["surface"])
            leg.pack(anchor="w", pady=(16, 8))
            lab(leg, "■", "hint", fg=C["cost"]).pack(side="left")
            lab(leg, " 預測曝光　", "hint").pack(side="left")
            lab(leg, "■", "hint", fg=C["accent"]).pack(side="left")
            lab(leg, " 實際曝光", "hint").pack(side="left")
            mx = max(max(c["pred"]["imp"], c["actual"]["imp"]) for c in filled) or 1
            for c in filled:
                row = tk.Frame(b, bg=C["surface"])
                row.pack(fill="x", pady=(0, 10))
                lab(row, c["kol_name"], "hint", fg=C["ink"], width=15, anchor="w").pack(side="left")
                cv = tk.Canvas(row, height=22, bg=C["surface"], highlightthickness=0)
                cv.pack(side="left", fill="x", expand=True)
                cv.bind("<Configure>", lambda e, c=c, cv=cv: self._bars(cv, c, mx, e.width))
        else:
            lab(b, "回填至少一筆實際成效後，這裡會顯示預測準不準。", "hint").pack(anchor="w")

        p2 = panel(right)
        p2.pack(fill="x", pady=(16, 0))
        b = p2.body
        lab(b, "校正模型", "h3").pack(anchor="w")
        lab(b, "用已回填的資料調整各平台的預測係數。每次只往實際結果修正一半，避免被單一案例帶偏。", "hint", wrap=380).pack(anchor="w")
        rows, any_change = [], False
        for pl in PLATFORMS:
            c, x = st.calib[pl], t[pl]
            cells = [PLAT_LABEL[pl], x["n"]]
            for key in ("views", "ctr", "cvr"):
                nv = blended(c[key], x[key])
                if x[key] and nv != c[key]:
                    any_change = True
                    cells.append((f"{c[key]:.2f} → {nv:.2f}", {"bold": True}))
                else:
                    cells.append(f"{c[key]:.2f}")
            rows.append(cells)
        table(b, ["平台", "筆數", "曝光係數", "點擊率係數", "轉換率係數"], rows, num_cols=(1, 2, 3, 4)).pack(anchor="w", fill="x", pady=(12, 0))
        btn = ttk.Button(b, text="套用校正", style="Primary.TButton", command=self._calibrate)
        btn.pack(anchor="w", pady=(12, 0))
        if not any_change:
            btn.state(["disabled"])
        lab(b, f"目前模型版本 v{len(st.calib_history)}。係數大於 1 代表原本低估，小於 1 代表高估。", "hint", wrap=380).pack(anchor="w", pady=(12, 0))

    @staticmethod
    def _bars(cv, c, mx, width):
        cv.delete("all")
        cv.create_rectangle(0, 2, width * c["pred"]["imp"] / mx, 10, fill=C["cost"], outline="")
        cv.create_rectangle(0, 13, width * c["actual"]["imp"] / mx, 21, fill=C["accent"], outline="")

    # ---------- 動作 ----------
    def _save(self, c, vars_):
        def v(key):
            x = to_num(vars_[key].get(), None)
            return x if x is not None and x >= 0 else None
        a = {"imp": v("imp"), "clicks": v("clicks"), "conv": v("conv"), "revenue": v("revenue")}
        if not (a["imp"] and a["imp"] > 0) or a["clicks"] is None or a["conv"] is None:
            self.app.toast("曝光要大於 0，點擊和轉換要填數字")
            return
        if a["revenue"] is None:
            a["revenue"] = a["conv"] * (c.get("aov") or 0)
        c["actual"] = a
        self.editing.discard(c["id"])
        self.app.persist()
        self.render()
        self.app.toast(f"已儲存 {c['kol_name']} 的實際成效")

    def _edit(self, cid):
        self.editing.add(cid)
        self.render()

    def _cancel(self, cid):
        self.editing.discard(cid)
        self.render()

    def _delete(self, cid):
        if not messagebox.askyesno("刪除專案", "確定刪除這個專案和它的回填資料？"):
            return
        self.app.state.campaigns = [c for c in self.app.state.campaigns if c["cid"] != cid]
        self.app.persist()
        self.render()
        self.app.tabs["data"].render()

    def _calibrate(self):
        v = self._apply()
        self.app.persist()
        self.app.render_all()
        self.app.toast(f"模型已更新到 v{v}")

    def _apply(self):
        st = self.app.state
        model = {"calib": st.calib, "calib_history": st.calib_history}
        v = apply_calibration(model, st.campaigns)
        st.calib = model["calib"]
        return v

    def _load_demo(self):
        st = self.app.state
        st.campaigns.extend(demo_campaigns(st.kols, st.calib, st.brief))
        self.app.persist()
        self.render()
        self.app.tabs["data"].render()
        self.app.toast("已載入範例結案資料")
