"""分頁 5：Instagram 抓取。輸入 IG 帳號清單抓數據，或從種子帳號的 @ 標註擴散找人。"""
import tkinter as tk
import webbrowser
from tkinter import ttk

from core.constants import AGES
from core.utils import fmt, fmt_w, pct, split_tags, to_num
from services.instagram_api import (UNCATEGORIZED, IGError, InstagramAPI, fetch_accounts, make_ctx, pool_all, pool_learn,
                                    snowball)
from services.textutil import parse_ig_handles

from .tab_youtube import CHECK, UNCHECK, grouped_reasons
from .theme import C, F
from .widgets import Collapsible, ScrollFrame, clear, empty_box, lab, panel

HELP_STEPS = [
    "打開 Graph API 測試工具（developers.facebook.com/tools/explorer），「Meta 應用程式」選你們的 App，「用戶或粉絲專頁」選「用戶權杖」。",
    "權限要有：pages_show_list、business_management、instagram_basic、instagram_manage_insights、pages_read_engagement。",
    "按「Generate Access Token」，授權時選「所有粉絲專頁和 Instagram 帳號」。",
    "點權杖左邊的 ⓘ →「在存取權杖工具中開啟」→ 最下面按「延伸存取權杖」，複製新的那串（60 天有效），貼到上面的欄位。",
]


class InstagramTab:
    def __init__(self, app, page):
        self.app = app
        self.api = InstagramAPI()
        self.results, self.excluded, self.checked = [], [], set()
        self.mode = "fetch"
        self.running = False
        self.last = None   # 被限制時記下要接著做的工作
        sf = ScrollFrame(page)
        sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        p = sf.inner
        lab(p, "Instagram 抓取", "h2").pack(anchor="w")
        lab(p, "輸入 IG 帳號清單，系統抓粉絲數和近期 12 篇貼文的數據，自動判斷內容是否相關、產生標籤。Instagram 不開放用關鍵字找創作者，"
               "可以先在「YouTube 搜尋」找人，再把他們的 IG 帳號一鍵帶過來。", "hint", wrap=1000).pack(anchor="w", pady=(0, 16))
        self._build_connect(p)
        self._build_list(p)
        self.out = tk.Frame(p, bg=C["paper"])
        self.out.pack(fill="x", pady=(16, 24))
        self._busy(False)
        self._tick()

    # ---------- 1. 連線 ----------
    def _build_connect(self, p):
        k = panel(p)
        k.pack(fill="x")
        b = k.body
        lab(b, "1. 連接 Instagram", "h3").pack(anchor="w")
        lab(b, "貼上 Meta 存取權杖就好，系統會自動找到你的 IG 專業帳號。權杖能讀取你的商家帳號資料，請勿分享給別人；"
               "勾選「記住」只會存在這台電腦的 config.json。", "hint", wrap=980).pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        self.v_token = tk.StringVar(value=self.app.config.get("ig_token", ""))
        self.v_remember = tk.BooleanVar(value=bool(self.app.config.get("ig_token")))
        ttk.Entry(row, textvariable=self.v_token, show="•", width=42).pack(side="left", padx=(0, 8))
        self.connect_btn = ttk.Button(row, text="連線", command=self._connect)
        self.connect_btn.pack(side="left", padx=(0, 12))
        ttk.Checkbutton(row, text="在這台電腦記住", variable=self.v_remember, command=self._remember).pack(side="left")
        self.v_token.trace_add("write", lambda *_: self._remember())

        self.acct_row = tk.Frame(b, bg=C["surface"])
        lab(self.acct_row, "使用的 IG 帳號", "hint").pack(side="left", padx=(0, 8))
        self.v_acct = tk.StringVar()
        self.acct_box = ttk.Combobox(self.acct_row, textvariable=self.v_acct, state="readonly", width=40)
        self.acct_box.pack(side="left")
        self.acct_box.bind("<<ComboboxSelected>>", lambda e: self._pick_acct())

        self.conn_msg = lab(b, "", "hint", wrap=980)
        self.conn_msg.pack(anchor="w", pady=(8, 0))
        qrow = tk.Frame(b, bg=C["surface"])
        qrow.pack(fill="x", pady=(6, 0))
        self.quota = lab(qrow, "", "hint", wrap=860)
        self.quota.pack(side="left")
        self.retry_btn = ttk.Button(qrow, text="現在試試", style="Small.TButton", command=self._retry)
        help_ = Collapsible(b, "還沒有權杖，或權杖過期了？（點開看取得方式）", bg=C["surface"])
        help_.pack(fill="x", pady=(12, 0))
        for i, s in enumerate(HELP_STEPS, 1):
            lab(help_.body, f"{i}. {s}", "hint", wrap=960).pack(anchor="w", pady=1)
        link = lab(help_.body, "開啟 Graph API 測試工具", "hint", fg=C["accent"], cursor="hand2")
        link.pack(anchor="w", pady=(4, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://developers.facebook.com/tools/explorer/"))

    def _remember(self):
        self.app.save_secret("ig_token", self.v_token.get().strip(), self.v_remember.get())

    def _status(self, text, ok=None):
        self.conn_msg.configure(text=text, fg=C["good"] if ok else C["bad"] if ok is False else C["muted"])

    def _connect(self):
        token = self.v_token.get().strip()
        if not token:
            self._status("請先貼上權杖。", False)
            return
        self._status("連線中…")
        self.connect_btn.state(["disabled"])

        def done(res):
            ok, msg = res
            self.connect_btn.state(["!disabled"])
            self._status(msg, ok and "注意" not in msg)
            accts = self.api.accts
            if accts:
                self.acct_box.configure(values=[f"@{a['username']}（粉專：{a['page']}）" for a in accts])
                self.acct_box.current(0)
                if len(accts) >= 2:
                    self.acct_row.pack(anchor="w", pady=(12, 0), before=self.conn_msg)
                else:
                    self.acct_row.pack_forget()
            self._busy(False)
            self._quota()

        def fail(e):
            self.connect_btn.state(["!disabled"])
            msg = "無法連到 Instagram，請確認網路。" if getattr(e, "network", False) else str(e)
            self._status(msg, False)
            self._busy(False)
            self._quota()

        self.app.run_bg(lambda: self.api.connect(token), done, fail)

    def _pick_acct(self):
        i = self.acct_box.current()
        if 0 <= i < len(self.api.accts):
            self.api.me = self.api.accts[i]

    # ---------- 額度 ----------
    def _quota(self):
        self.quota.configure(text=self.api.quota_text(), fg=C["bad"] if self.api.blocked_until() else C["muted"])
        if self.api.blocked_until():
            self.retry_btn.pack(side="left", padx=(8, 0), anchor="n")
        else:
            self.retry_btn.pack_forget()

    def _retry(self):
        self.api.clear_block()
        self._quota()
        if self.last:
            self._resume()
        else:
            self.app.toast("已解除等待，可以再按一次抓取試試")

    def _tick(self):
        self._quota()
        if self.last and self.api.me and not self.running and not self.api.blocked_until():
            self._resume()
        self.app.root.after(30000, self._tick)

    def _resume(self):
        if not self.last or not self.api.me or self.running:
            return
        fn = self.last
        self.last = None
        self.app.toast("Instagram 額度恢復了，接著抓剩下的帳號")
        (self._fetch if fn == "fetch" else self._snow)()

    # ---------- 2. 帳號清單 ----------
    def _build_list(self, p):
        k = panel(p)
        k.pack(fill="x", pady=(16, 0))
        b = k.body
        lab(b, "2. 要查詢的帳號", "h3").pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(8, 12))
        lab(row, "從候選人資料庫載入", "hint").pack(side="left", padx=(0, 8))
        self.v_pool = tk.StringVar()
        self.pool_box = ttk.Combobox(row, textvariable=self.v_pool, state="readonly", width=24)
        self.pool_box.pack(side="left", padx=(0, 8))
        ttk.Button(row, text="載入", style="Small.TButton", command=self._load_pool).pack(side="left", padx=(0, 12))
        lab(row, "資料庫來自網紅排行網站與媒體報導整理的真實帳號", "hint").pack(side="left")
        self.render_pool()

        lab(b, "IG 帳號（一行一個，可以貼 @帳號 或 IG 網址）", "small").pack(anchor="w", pady=(0, 3))
        self.txt = tk.Text(b, height=6, font=F["body"], relief="flat", highlightthickness=1, highlightbackground=C["line"],
                           highlightcolor=C["accent"], bg=C["surface"], padx=8, pady=6, wrap="word")
        self.txt.pack(fill="x")

        form = tk.Frame(b, bg=C["surface"])
        form.pack(fill="x", pady=(12, 0))
        self.v = {key: tk.StringVar(value=val) for key, val in
                  [("words", ""), ("negs", ""), ("label", ""), ("female", "50"), ("age", "25-34"), ("minf", "10000"), ("maxf", "")]}
        self.v_tw = tk.BooleanVar(value=True)
        specs = [("words", "相關詞（可留空，留空就不篩選）"), ("negs", "排除詞（可留空）"), ("label", "分類名稱（留空 = 第一個相關詞）"),
                 ("female", "受眾女性比例估計（%）"), ("age", "主要受眾年齡"), ("minf", "粉絲數下限"), ("maxf", "粉絲數上限（可留空）")]
        for i, (key, title) in enumerate(specs):
            f = tk.Frame(form, bg=C["surface"])
            f.grid(row=i // 4, column=i % 4, sticky="ew", padx=(0, 16), pady=(0, 12))
            form.grid_columnconfigure(i % 4, weight=1, uniform="i")
            lab(f, title, "small").pack(anchor="w", pady=(0, 3))
            if key == "age":
                ttk.Combobox(f, textvariable=self.v[key], values=AGES, state="readonly").pack(fill="x")
            else:
                ttk.Entry(f, textvariable=self.v[key]).pack(fill="x")
        ttk.Checkbutton(form, text="只要台灣創作者", variable=self.v_tw).grid(row=1, column=3, sticky="sw", pady=(0, 16))
        lab(b, "粉絲數和地區條件會套用在擴散找人；你自己貼的清單不會被刪掉，只會標記並取消勾選。", "hint").pack(anchor="w")

        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        self.go_btn = ttk.Button(row, text="抓取清單上的帳號", style="Primary.TButton", command=self._fetch)
        self.go_btn.pack(side="left", padx=(0, 12))
        lab(row, "一次最多 50 個帳號。只能查商業或創作者帳號。", "hint").pack(side="left")

        sn = tk.Frame(b, bg=C["sunk"], padx=16, pady=14)
        sn.pack(fill="x", pady=(16, 0))
        lab(sn, "找更多人：拉出種子標註過的所有帳號，並自動分類", "h3").pack(anchor="w")
        lab(sn, "「抓取」只會查清單上的帳號；要找新的人請按這裡。系統把清單上的帳號當「種子」，讀他們最近的貼文，找出被 @ 標註的其他帳號，"
                "排除公司、品牌、店家和本人的分身帳號，剩下的創作者依貼文內容自動分類（美妝、美食、親子、搞笑娛樂等）。相關詞可留空；"
                "有填的話，內容相關的人排前面並預設勾選。", "hint", wrap=960).pack(anchor="w")
        r2 = tk.Frame(sn, bg=C["sunk"])
        r2.pack(anchor="w", pady=(10, 0))
        lab(r2, "最多檢查幾個被標註的帳號", "hint").pack(side="left", padx=(0, 8))
        self.v_max = tk.StringVar(value="30")
        ttk.Entry(r2, textvariable=self.v_max, width=6).pack(side="left", padx=(0, 8))
        self.snow_btn = ttk.Button(r2, text="開始擴散", command=self._snow)
        self.snow_btn.pack(side="left")
        lab(sn, "Instagram 每小時大約只能查 200 個帳號，種子最多取 15 個。", "hint").pack(anchor="w", pady=(8, 0))

        self.prog_lab = lab(b, "", "hint", wrap=980)
        self.prog_lab.pack(anchor="w", pady=(12, 0))
        self.prog = ttk.Progressbar(b, mode="determinate", maximum=1.0)

    def render_pool(self):
        allp = pool_all(self.app.state)
        extra = self.app.state.pool_extra or {}
        self._pool_keys = list(allp)
        vals = []
        for kk, v in allp.items():
            ex = len(extra.get(kk, []))
            vals.append(f"{kk}（{len(v)}{f'，含新增 {ex}' if ex else ''}）")
        cur = self.pool_box.current() if self.pool_box.get() else 0
        self.pool_box.configure(values=vals)
        if vals:
            self.pool_box.current(min(max(cur, 0), len(vals) - 1))

    def _load_pool(self):
        i = self.pool_box.current()
        if i < 0:
            return
        key = self._pool_keys[i]
        hs = pool_all(self.app.state)[key]
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(hs))
        self.v["label"].set(key)
        self.app.toast(f"已載入「{key}」{len(hs)} 個帳號，按「抓取清單上的帳號」")

    def receive(self, handles, label, words, negs):
        """從 YouTube 分頁帶過來的 IG 帳號。"""
        cur = parse_ig_handles(self.txt.get("1.0", "end"))
        for h in handles:
            if h not in cur:
                cur.append(h)
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(cur))
        for key, val in (("label", label), ("words", words), ("negs", negs)):
            if val and not self.v[key].get():
                self.v[key].set(val)
        self.app.go("instagram")
        self.app.toast(f"已帶入 {len(handles)} 個 IG 帳號，按「連線」後再按「抓取」")

    # ---------- 抓取 ----------
    def _ctx(self, **extra):
        words = split_tags(self.v["words"].get())
        return make_ctx(words, split_tags(self.v["negs"].get()), self.v["label"].get().strip(),
                        to_num(self.v["female"].get(), 50) or 50, self.v["age"].get(), to_num(self.v["minf"].get(), 0) or 0,
                        to_num(self.v["maxf"].get(), 0) or 0, self.v_tw.get(), **extra)

    def _busy(self, on):
        self.running = on
        for b in (self.go_btn, self.snow_btn):
            b.state(["disabled"] if on or not self.api.me else ["!disabled"])

    def _progress(self, text, frac=None):
        def upd():
            self.prog_lab.configure(text=text)
            if frac is None:
                self.prog.pack_forget()
            else:
                self.prog.pack(fill="x", pady=(6, 0))
                self.prog["value"] = frac
        self.app.ui(upd)

    def _run(self, mode, work):
        self._busy(True)
        clear(self.out)

        def done(res):
            self._busy(False)
            self._quota()
            if res["stopped"]:
                self.last = mode
            self.results, self.excluded, self.mode = res["found"], res["excluded"], mode
            self.checked = {i for i, r in enumerate(self.results)
                            if not (r.get("removed") or r.get("low") or r.get("brand") or r.get("flags"))}
            self._progress(res["msg"], 1)
            self.render_results()

        def fail(e):
            self._busy(False)
            self._quota()
            self._progress("", None)
            clear(self.out)
            msg = "無法連到 Instagram。" if getattr(e, "network", False) else str(e)
            empty_box(self.out, msg).pack(fill="x")
            if isinstance(e, IGError) and e.expired:
                self.api.me = None
                self._busy(False)
                self._status("權杖已過期，請重新產生後貼上，再按「連線」。", False)

        self.app.run_bg(work, done, fail)

    def _fetch(self):
        if not self.api.me:
            self.app.toast("請先按「連線」")
            return
        handles = parse_ig_handles(self.txt.get("1.0", "end"))[:50]
        if not handles:
            self.app.toast("請輸入至少一個 IG 帳號")
            return
        ctx = self._ctx(auto=not self.v["label"].get().strip())
        st = self.app.state
        self._run("fetch", lambda: fetch_accounts(self.api, st, handles, ctx, self._progress))

    def _snow(self):
        if not self.api.me:
            self.app.toast("請先按「連線」")
            return
        seeds = parse_ig_handles(self.txt.get("1.0", "end"))[:15]
        if not seeds:
            self.app.toast("請先在清單放幾個種子帳號")
            return
        ctx = self._ctx(auto=True, hard=True)
        st = self.app.state
        mx = int(to_num(self.v_max.get(), 30) or 30)
        self._run("snow", lambda: snowball(self.api, st, seeds, ctx, mx, self._progress))

    # ---------- 結果 ----------
    def render_results(self):
        clear(self.out)
        ex_text = grouped_reasons(self.excluded, 6)
        if not self.results:
            empty_box(self.out, "沒有可加入的帳號。").pack(fill="x")
            if self.excluded:
                c = Collapsible(self.out, f"已排除 {len(self.excluded)} 個帳號（點開看原因）")
                c.pack(fill="x", pady=(12, 0))
                lab(c.body, ex_text, "hint", wrap=980).pack(anchor="w")
            return
        pn = panel(self.out)
        pn.pack(fill="x")
        b = pn.body
        head = tk.Frame(b, bg=C["surface"])
        head.pack(fill="x")
        lab(head, "抓取結果", "h3").pack(side="left")
        ttk.Button(head, text="加入勾選的 KOL", style="Primary.TButton", command=self._add).pack(side="right")
        ttk.Button(head, text="全選", style="Small.TButton", command=self._all).pack(side="right", padx=(0, 8))
        lab(b, "點第一欄勾選或取消，點兩下開啟 IG。", "hint").pack(anchor="w", pady=(4, 8))

        cols = [("ck", "", 36, "center"), ("name", "帳號", 170, "w"), ("handle", "@", 130, "w"), ("fans", "粉絲", 70, "e"),
                ("views", "平均觀看", 80, "e"), ("likes", "平均按讚", 70, "e"), ("share", "內容相關", 80, "e"),
                ("price", "估計報價", 80, "e"), ("cat", "分類", 90, "w"), ("flag", "標記", 170, "w"), ("tags", "標籤", 180, "w")]
        if self.mode == "snow":
            cols.append(("by", "被誰標註", 160, "w"))
        tv = ttk.Treeview(b, columns=[c[0] for c in cols], show="headings", height=min(len(self.results), 15), selectmode="none")
        for key, title, w, anchor in cols:
            tv.heading(key, text=title, anchor=anchor)
            tv.column(key, width=w, anchor=anchor, stretch=key in ("name", "tags", "flag"))
        for i, r in enumerate(self.results):
            k = r["k"]
            name = k["name"] + (f"（{r['src']}）" if r.get("src") else "")
            flags = []
            if r.get("exists"):
                flags.append("已在資料中，會更新")
            if r.get("removed"):
                flags.append("曾被刪除")
            if r.get("brand"):
                flags.append("疑似品牌／店家")
            if r.get("low"):
                flags.append("相關度低")
            flags += r.get("flags") or []
            vals = [CHECK if i in self.checked else UNCHECK, name, "@" + k["handle"], fmt_w(k["followers"]),
                    fmt_w(k["avg_views"]) + ("*" if r.get("est_views") else ""), fmt_w(k["avg_likes"]),
                    "—" if r.get("share") is None else pct(r["share"], 0), f"NT${fmt(k['price'])}", k["category"],
                    "、".join(flags), "、".join(k["tags"][:4])]
            if self.mode == "snow":
                by = r.get("by") or []
                vals.append(f"{len(by)} 位：" + "、".join("@" + x for x in by[:3]) + (" 等" if len(by) > 3 else ""))
            tv.insert("", "end", iid=str(i), values=vals)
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
                webbrowser.open(f"https://www.instagram.com/{self.results[int(iid)]['k']['handle']}/")
        tv.bind("<Button-1>", click)
        tv.bind("<Double-1>", dbl)

        if self.mode == "snow":
            ttk.Button(b, text="把勾選的帳號加進清單，當下一輪種子", command=self._to_seeds).pack(anchor="w", pady=(12, 0))
        if any(r.get("low") for r in self.results):
            lab(b, "標「相關度低」的帳號，近期貼文很少直接寫到你的相關詞，所以預設不勾選。如果你確定要找他，自己勾起來就好；"
                   "也可以換更具體的相關詞，例如把「生活」改成「日常、vlog、家庭、穿搭」。", "hint", wrap=980).pack(anchor="w", pady=(12, 0))
        if any(r.get("est_views") for r in self.results):
            lab(b, "* 近期貼文都是圖片、沒有觀看數，以平均按讚 × 10 估計。", "hint").pack(anchor="w", pady=(8, 0))
        if self.excluded:
            c = Collapsible(b, f"已排除 {len(self.excluded)} 個帳號（點開看原因）")
            c.pack(fill="x", pady=(16, 0))
            lab(c.body, ex_text, "hint", wrap=980).pack(anchor="w")

    def _all(self):
        self.checked = set(range(len(self.results)))
        for i in range(len(self.results)):
            self.tv.set(str(i), "ck", CHECK)

    def _to_seeds(self):
        pick = [self.results[i]["k"]["handle"].lower() for i in sorted(self.checked)]
        if not pick:
            self.app.toast("沒有勾選任何帳號")
            return
        cur = parse_ig_handles(self.txt.get("1.0", "end"))
        for h in pick:
            if h not in cur:
                cur.append(h)
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(cur))
        self.app.toast(f"已加入 {len(pick)} 個種子，再按一次「開始擴散」就會往外找")

    def _add(self):
        pick = [self.results[i] for i in sorted(self.checked)]
        if not pick:
            self.app.toast("沒有勾選任何帳號")
            return
        added = updated = 0
        for r in pick:
            if self.app.state.upsert_kol(r["k"]) == "added":
                added += 1
            else:
                updated += 1
            r["exists"], r["removed"] = True, False
        learned = pool_learn(self.app.state, [(r["k"]["category"] if r["k"]["category"] != UNCATEGORIZED else "", r["k"]["handle"])
                                              for r in pick if not r.get("brand")])
        self.app.persist()
        self.app.render_all()
        self.render_pool()
        self.render_results()
        extra = f"，並把 {learned} 個新帳號存進候選人資料庫" if learned else ""
        self.app.toast(f"已加入 {added} 位、更新 {updated} 位{extra}")
