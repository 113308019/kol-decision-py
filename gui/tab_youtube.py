"""分頁 4：YouTube 搜尋。用關鍵字找台灣的 YouTuber，勾選後加入 KOL 資料。"""
import tkinter as tk
import webbrowser
from tkinter import ttk

from core.constants import AGES
from core.utils import fmt, fmt_w, pct, to_num
from services.http import NetworkError
from services.youtube_api import NETWORK_MSG, YouTubeAPI, search_creators

from .theme import C
from .widgets import Collapsible, ScrollFrame, clear, empty_box, lab, panel

CHECK, UNCHECK = "☑", "☐"


def grouped_reasons(excluded, n=5):
    groups = {}
    for title, why in excluded:
        groups.setdefault(why, []).append(title)
    lines = []
    for why, names in sorted(groups.items(), key=lambda x: -len(x[1])):
        more = f" 等 {len(names)} 個" if len(names) > n else ""
        lines.append(f"• {why}：{'、'.join(names[:n])}{more}")
    return "\n".join(lines)


class YouTubeTab:
    def __init__(self, app, page):
        self.app = app
        self.results, self.excluded, self.guests = [], [], {}
        self.checked = set()
        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        p = sf.inner
        lab(p, "YouTube 即時搜尋", "h2").pack(anchor="w")
        lab(p, "用關鍵字找台灣的 YouTuber，直接從 YouTube Data API 抓數據，勾選後加入 KOL 資料。", "hint").pack(anchor="w", pady=(0, 16))

        # API key
        k = panel(p)
        k.pack(fill="x")
        b = k.body
        lab(b, "API key", "h3").pack(anchor="w")
        lab(b, "key 預設只存在程式的記憶體裡，關掉程式就會清除。勾選「記住」會存在這台電腦的 config.json（已設定不會上傳 GitHub）；"
               "公用電腦請不要勾。建議到 Google Cloud Console 把這把 key 設定為只允許 YouTube Data API v3。", "hint", wrap=980).pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        self.v_key = tk.StringVar(value=app.config.get("yt_key", ""))
        self.v_remember = tk.BooleanVar(value=bool(app.config.get("yt_key")))
        ttk.Entry(row, textvariable=self.v_key, show="•", width=42).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="測試連線", command=self._test).pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row, text="在這台電腦記住", variable=self.v_remember, command=self._remember).pack(side="left")
        self.v_key.trace_add("write", lambda *_: self._remember())
        self.test_msg = lab(b, "", "hint")
        self.test_msg.pack(anchor="w", pady=(8, 0))

        # 搜尋條件
        s = panel(p)
        s.pack(fill="x", pady=(16, 0))
        b = s.body
        lab(b, "搜尋條件", "h3").pack(anchor="w", pady=(0, 8))
        form = tk.Frame(b, bg=C["surface"])
        form.pack(fill="x")
        self.v = {key: tk.StringVar(value=val) for key, val in
                  [("q", ""), ("words", ""), ("negs", ""), ("label", ""), ("female", "50"), ("age", "25-34"), ("want", "15"), ("min", "10000")]}
        specs = [("q", "搜尋關鍵字（例如：汽車用品 開箱）"), ("words", "相關詞（判斷影片內容）"), ("negs", "排除詞（可留空）"),
                 ("label", "分類名稱（留空 = 第一個相關詞）"), ("female", "受眾女性比例估計（%）"), ("age", "主要受眾年齡"),
                 ("want", "最多找幾位"), ("min", "最少訂閱數")]
        for i, (key, title) in enumerate(specs):
            f = tk.Frame(form, bg=C["surface"])
            f.grid(row=i // 4, column=i % 4, sticky="ew", padx=(0, 16), pady=(0, 12))
            form.grid_columnconfigure(i % 4, weight=1, uniform="y")
            lab(f, title, "small").pack(anchor="w", pady=(0, 3))
            if key == "age":
                ttk.Combobox(f, textvariable=self.v[key], values=AGES, state="readonly").pack(fill="x")
            else:
                ttk.Entry(f, textvariable=self.v[key]).pack(fill="x")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(4, 0))
        self.go_btn = ttk.Button(row, text="搜尋", style="Primary.TButton", command=self._search)
        self.go_btn.pack(side="left", padx=(0, 12))
        lab(row, "每次搜尋約用 250 單位額度，每天免費 10,000 單位。", "hint").pack(side="left")
        self.prog_lab = lab(b, "", "hint", wrap=980)
        self.prog_lab.pack(anchor="w", pady=(12, 0))
        self.prog = ttk.Progressbar(b, mode="determinate", maximum=1.0)

        self.out = tk.Frame(p, bg=C["paper"])
        self.out.pack(fill="x", pady=(16, 24))

    # ---------- key ----------
    def _remember(self):
        self.app.save_secret("yt_key", self.v_key.get().strip(), self.v_remember.get())

    def _api(self):
        key = self.v_key.get().strip()
        return YouTubeAPI(key) if key else None

    def _test(self):
        api = self._api()
        if not api:
            self.test_msg.configure(text="請先輸入 API key。", fg=C["bad"])
            return
        self.test_msg.configure(text="測試中…", fg=C["muted"])

        def fail(e):
            self.test_msg.configure(text=NETWORK_MSG if isinstance(e, NetworkError) else str(e), fg=C["bad"])
        self.app.run_bg(api.test, lambda _: self.test_msg.configure(text="連線成功，可以開始搜尋。", fg=C["good"]), fail)

    # ---------- 搜尋 ----------
    def _progress(self, text, frac=None):
        def upd():
            self.prog_lab.configure(text=text)
            if frac is None:
                self.prog.pack_forget()
            else:
                self.prog.pack(fill="x", pady=(6, 0))
                self.prog["value"] = frac
        self.app.ui(upd)

    def _search(self):
        api = self._api()
        if not api:
            self.app.toast("請先輸入 API key")
            return
        q = self.v["q"].get().strip()
        if not q:
            self.app.toast("請輸入搜尋關鍵字")
            return
        self.go_btn.state(["disabled"])
        clear(self.out)
        st = self.app.state
        args = dict(q=q, words_text=self.v["words"].get(), negs_text=self.v["negs"].get(), label=self.v["label"].get(),
                    female=to_num(self.v["female"].get(), 50) or 50, age=self.v["age"].get(),
                    want=int(to_num(self.v["want"].get(), 15) or 15), min_subs=int(to_num(self.v["min"].get(), 0) or 0))

        def work():
            return search_creators(api, state=st, progress=self._progress, **args)

        def done(res):
            self.go_btn.state(["!disabled"])
            if res.get("empty"):
                return
            self.results, self.excluded, self.guests = res["results"], res["excluded"], res["guests"]
            self.checked = {i for i, r in enumerate(self.results) if not r["removed"]}
            self.render_results()

        def fail(e):
            self.go_btn.state(["!disabled"])
            self._progress("", None)
            clear(self.out)
            empty_box(self.out, NETWORK_MSG if isinstance(e, NetworkError) else str(e)).pack(fill="x")

        self.app.run_bg(work, done, fail)

    def render_results(self):
        clear(self.out)
        ex_text = grouped_reasons(self.excluded)
        if not self.results:
            empty_box(self.out, "沒有符合條件的頻道。可以換關鍵字、多給幾個相關詞，或降低最少訂閱數。").pack(fill="x")
            if self.excluded:
                c = Collapsible(self.out, f"已排除 {len(self.excluded)} 個頻道（點開看原因）")
                c.pack(fill="x", pady=(12, 0))
                lab(c.body, ex_text, "hint", wrap=980).pack(anchor="w")
            return
        pn = panel(self.out)
        pn.pack(fill="x")
        b = pn.body
        head = tk.Frame(b, bg=C["surface"])
        head.pack(fill="x")
        lab(head, "搜尋結果", "h3").pack(side="left")
        ttk.Button(head, text="加入勾選的 KOL", style="Primary.TButton", command=self._add).pack(side="right")
        ttk.Button(head, text="全選", style="Small.TButton", command=self._all).pack(side="right", padx=(0, 8))
        lab(b, "點第一欄勾選或取消，點兩下開啟頻道。", "hint").pack(anchor="w", pady=(4, 8))

        cols = [("ck", "", 36, "center"), ("name", "頻道", 200, "w"), ("handle", "帳號", 140, "w"), ("subs", "訂閱", 80, "e"),
                ("views", "平均觀看", 80, "e"), ("share", "內容相關", 70, "e"), ("price", "估計報價", 90, "e"),
                ("tags", "標籤", 220, "w"), ("ig", "IG", 120, "w"), ("note", "備註", 120, "w")]
        tv = ttk.Treeview(b, columns=[c[0] for c in cols], show="headings", height=min(len(self.results), 15), selectmode="none")
        for key, title, w, anchor in cols:
            tv.heading(key, text=title, anchor=anchor)
            tv.column(key, width=w, anchor=anchor, stretch=key in ("name", "tags"))
        for i, r in enumerate(self.results):
            k = r["k"]
            note = "已在資料中，會更新" if r["exists"] else ""
            if r["removed"]:
                note = "曾被刪除"
            tv.insert("", "end", iid=str(i), values=(CHECK if i in self.checked else UNCHECK, k["name"], "@" + k["handle"],
                                                       fmt_w(k["followers"]), fmt_w(k["avg_views"]), pct(r["share"], 0),
                                                       f"NT${fmt(k['price'])}", "、".join(k["tags"][:4]),
                                                       "@" + r["ig"] if r["ig"] else "—", note))
        tv.pack(fill="x")
        self.tv = tv

        def click(e):
            if tv.identify_column(e.x) == "#1" and tv.identify_region(e.x, e.y) == "cell":
                iid = tv.identify_row(e.y)
                if iid:
                    i = int(iid)
                    self.checked.symmetric_difference_update({i})
                    tv.set(iid, "ck", CHECK if i in self.checked else UNCHECK)

        def dbl(e):
            iid = tv.identify_row(e.y)
            if iid:
                webbrowser.open("https://www.youtube.com/@" + self.results[int(iid)]["k"]["handle"])
        tv.bind("<Button-1>", click)
        tv.bind("<Double-1>", dbl)

        own = {r["ig"] for r in self.results if r["ig"]}
        guests = [h for h in self.guests if h not in own]
        if guests:
            row = tk.Frame(b, bg=C["surface"])
            row.pack(anchor="w", pady=(12, 0))
            ttk.Button(row, text=f"把影片裡提到的 {len(guests)} 個其他 IG 帳號帶到「Instagram 抓取」", command=self._send_guests).pack(side="left", padx=(0, 8))
            lab(row, "來賓、合作對象、被推薦的創作者，很多人沒有自己的 YouTube", "hint").pack(side="left")
        if own:
            row = tk.Frame(b, bg=C["surface"])
            row.pack(anchor="w", pady=(12, 0))
            ttk.Button(row, text=f"把找到的 {len(own)} 個 IG 帳號帶到「Instagram 抓取」", command=self._send_own).pack(side="left", padx=(0, 8))
            lab(row, "從頻道簡介和影片說明裡的 IG 連結找到的", "hint").pack(side="left")
        if self.excluded:
            c = Collapsible(b, f"已排除 {len(self.excluded)} 個頻道（點開看原因）")
            c.pack(fill="x", pady=(16, 0))
            lab(c.body, ex_text, "hint", wrap=980).pack(anchor="w")

    def _all(self):
        self.checked = set(range(len(self.results)))
        for i in range(len(self.results)):
            self.tv.set(str(i), "ck", CHECK)

    def _add(self):
        pick = [self.results[i] for i in sorted(self.checked)]
        if not pick:
            self.app.toast("沒有勾選任何頻道")
            return
        added = updated = 0
        for r in pick:
            if self.app.state.upsert_kol(r["k"]) == "added":
                added += 1
            else:
                updated += 1
            r["exists"], r["removed"] = True, False
        self.app.persist()
        self.app.render_all()
        self.render_results()
        self.app.toast(f"已加入 {added} 位、更新 {updated} 位，到「推薦組合」就能用")

    def _send_own(self):
        self.app.tabs["instagram"].receive([r["ig"] for r in self.results if r["ig"]], self.v["label"].get().strip(),
                                           self.v["words"].get().strip(), self.v["negs"].get().strip())

    def _send_guests(self):
        own = {r["ig"] for r in self.results if r["ig"]}
        hs = [h for h, by in sorted(self.guests.items(), key=lambda x: -len(x[1])) if h not in own][:50]
        self.app.tabs["instagram"].receive(hs, self.v["label"].get().strip(), self.v["words"].get().strip(), self.v["negs"].get().strip())
