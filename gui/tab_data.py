"""分頁 6：資料與模型。CSV 匯入匯出、整包備份、平台基準、權重、已刪除的 KOL、模型版本。"""
import json
import tkinter as tk
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from core.constants import AGES, BENCH, GOALS, PARTS, PART_LABEL, PLAT_LABEL, PLATFORMS
from core.storage import AppState, campaigns_to_csv, import_csv, kols_to_csv, template_csv
from core.utils import pct

from .theme import C
from .widgets import ScrollFrame, clear, lab, panel, table

FIELD_DOCS = [
    ("name", "顯示名稱（必填）"), ("handle", "帳號，不含 @"), ("platform", "IG、YouTube、TikTok、X（必填）"),
    ("category", "分類名稱，可自訂，例如運動保健"),
    ("tags", "內容標籤，用分號分隔，例如 物理治療;復健;肩頸。沒填會用 category 代替"),
    ("followers", "粉絲或訂閱數（必填）"), ("avg_views", "近期每篇平均觀看（必填）"),
    ("avg_likes／avg_comments", "近期每篇平均按讚、留言（必填）"), ("posts_30d", "近 30 天發文數"),
    ("growth_30d", "近 30 天粉絲成長率（%）"), ("price", "每篇合作報價（新台幣，必填）"),
    ("female_pct", "受眾女性比例（%），API 拿不到時填估計值"), ("main_age", "主要受眾年齡：" + "、".join(AGES)),
    ("source", "資料來源備註"),
    ("sp_ratio", "業配表現（選填）：業配影片觀看中位數 ÷ 一般影片觀看中位數，1 代表業配不掉量。YouTube 搜尋會自動算"),
    ("sp_n／sp_share", "找到幾支業配影片、業配占近期影片的比例（選填）"),
]


def save_text(default_name, content, kind):
    types = {"csv": [("CSV 檔", "*.csv")], "json": [("JSON 檔", "*.json")]}[kind]
    path = filedialog.asksaveasfilename(initialfile=default_name, defaultextension="." + kind, filetypes=types)
    if not path:
        return None
    with open(path, "w", encoding="utf-8-sig" if kind == "csv" else "utf-8", newline="") as f:
        f.write(content)
    return path


class DataTab:
    def __init__(self, app, page):
        self.app = app
        self.sf = ScrollFrame(page)
        self.sf.pack(fill="both", expand=True, padx=(24, 12), pady=(8, 0))
        self.import_text = ""
        self.import_msg = ("", None)
        self.backup_msg = ("", None)

    def render(self):
        st = self.app.state
        out = self.sf.inner
        if hasattr(self, "txt") and self.txt.winfo_exists():
            self.import_text = self.txt.get("1.0", "end-1c")
        clear(out)
        counts, srcs = {}, {}
        for k in st.kols:
            counts[k["platform"]] = counts.get(k["platform"], 0) + 1
            s = k.get("source") or "—"
            srcs[s] = srcs.get(s, 0) + 1
        lab(out, "資料與模型", "h2").pack(anchor="w")
        summary = (f"目前共 {len(st.kols)} 位 KOL：" + "、".join(f"{PLAT_LABEL[p]} {counts.get(p, 0)} 位" for p in PLATFORMS)
                   + "。來源：" + "、".join(f"{s} {n} 位" for s, n in srcs.items()) + "。")
        lab(out, summary, "hint", wrap=1150).pack(anchor="w", pady=(0, 16))
        sp = panel(out)
        sp.pack(fill="x", pady=(0, 20))
        self._sync(sp.body)

        grid = tk.Frame(out, bg=C["paper"])
        grid.pack(fill="x", pady=(0, 24))
        grid.grid_columnconfigure(0, weight=1, uniform="g")
        grid.grid_columnconfigure(1, weight=1, uniform="g")
        cells = [self._import, self._fields, self._backup, self._export, self._bench, self._weights, self._removed, self._history]
        for i, fn in enumerate(cells):
            pn = panel(grid)
            pn.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 10) if i % 2 == 0 else (10, 0), pady=(0, 20))
            fn(pn.body)

    # ---------- 各區塊 ----------
    def _sync(self, b):
        sync = self.app.sync
        lab(b, "雲端同步（跟網頁版、其他電腦自動同步）", "h3").pack(anchor="w")
        lab(b, "貼上 GitHub 權杖後，資料會自動存到你 GitHub 帳號裡的一個私人 Gist。網頁版和這個程式貼同一把權杖，"
               "就會讀寫同一份資料：在網頁版回填、校正，打開這裡就是最新的，反過來也一樣。"
               "權杖只需要 gist 權限，不會動到你的程式碼；勾選「記住」會存在這台電腦的 config.json（不會上傳 GitHub）。",
            "hint", wrap=1100).pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        if not hasattr(self, "v_gh"):
            self.v_gh = tk.StringVar(value=self.app.config.get("gh_token", ""))
            self.v_gh_rem = tk.BooleanVar(value=bool(self.app.config.get("gh_token")))
        ttk.Entry(row, textvariable=self.v_gh, show="•", width=40).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="連線並同步", style="Primary.TButton", command=self._gh_connect).pack(side="left", padx=(0, 8))
        ttk.Checkbutton(row, text="在這台電腦記住", variable=self.v_gh_rem, command=self._gh_remember).pack(side="left", padx=(0, 12))
        if sync.connected:
            ttk.Button(row, text="立即同步", command=lambda: sync.pull()).pack(side="left", padx=(0, 8))
            ttk.Button(row, text="停止同步", style="Danger.TButton", command=self._gh_stop).pack(side="left")
        self.gh_msg = lab(b, "", "hint", wrap=1100)
        self.gh_msg.pack(anchor="w", pady=(8, 0))
        sync.on_msg = self._gh_show
        self._gh_show()
        link = lab(b, "還沒有權杖？點這裡到 GitHub 產生（只要勾 gist，到期日可選 90 天或不過期）", "hint", fg=C["accent"], cursor="hand2")
        link.pack(anchor="w", pady=(6, 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(
            "https://github.com/settings/tokens/new?scopes=gist&description=KOL%20system%20sync"))

    def _gh_show(self):
        if not getattr(self, "gh_msg", None) or not self.gh_msg.winfo_exists():
            return
        text, ok = self.app.sync.msg
        self.gh_msg.configure(text=text, fg=C["good"] if ok else C["bad"] if ok is False else C["muted"])

    def _gh_remember(self):
        self.app.save_secret("gh_token", self.v_gh.get().strip(), self.v_gh_rem.get())

    def _gh_connect(self):
        self._gh_remember()
        self.app.sync.connect(self.v_gh.get())

    def _gh_stop(self):
        self.v_gh.set("")
        self.v_gh_rem.set(False)
        self.app.sync.stop()
        self.render()

    def _import(self, b):
        lab(b, "匯入 KOL 資料", "h3").pack(anchor="w")
        lab(b, "選擇 CSV 檔，或直接貼上內容。TikTok 等抓不到的平台，可以手動填好再匯入。", "hint", wrap=520).pack(anchor="w")
        ttk.Button(b, text="選擇 CSV 檔…", style="Small.TButton", command=self._pick_csv).pack(anchor="w", pady=(10, 6))
        self.txt = tk.Text(b, height=6, font=("Courier", 10), relief="flat", highlightthickness=1, highlightbackground=C["line"],
                           highlightcolor=C["accent"], bg=C["surface"], padx=8, pady=6, wrap="none")
        self.txt.pack(fill="x")
        self.txt.insert("1.0", self.import_text)
        self.v_mode = tk.StringVar(value="merge")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(10, 0))
        ttk.Radiobutton(row, text="合併（同平台同帳號會更新）", variable=self.v_mode, value="merge").pack(side="left", padx=(0, 12))
        ttk.Radiobutton(row, text="全部取代", variable=self.v_mode, value="replace").pack(side="left")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(10, 0))
        ttk.Button(row, text="匯入", style="Primary.TButton", command=self._do_import).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="下載範本", command=lambda: self._save("kol_template.csv", template_csv(), "csv")).pack(side="left")
        text, ok = self.import_msg
        if text:
            lab(b, text, "hint", fg=C["good"] if ok else C["bad"], wrap=520).pack(anchor="w", pady=(10, 0))

    def _fields(self, b):
        lab(b, "欄位說明", "h3").pack(anchor="w", pady=(0, 4))
        table(b, ["欄位", "內容"], [[f, (d, {"wrap": 360})] for f, d in FIELD_DOCS]).pack(anchor="w", fill="x")

    def _backup(self, b):
        lab(b, "整包備份與還原", "h3").pack(anchor="w")
        lab(b, "資料存在這台電腦的 data 資料夾。要換電腦，先在原本的電腦按「匯出全部資料」，再到新電腦按「匯入全部資料」選那個檔案。"
               "包含 KOL、結案紀錄、模型校正、合作條件和候選人資料庫新增的帳號；不包含 API key 和權杖。"
               "網頁版匯出的備份檔也可以直接匯入。", "hint", wrap=520).pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(12, 0))
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        ttk.Button(row, text="匯出全部資料", style="Primary.TButton",
                   command=lambda: self._save(f"kol-backup-{stamp}.json", json.dumps(self.app.state.to_backup(), ensure_ascii=False),
                                              "json")).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="匯入全部資料", command=self._restore).pack(side="left")
        text, ok = self.backup_msg
        if text:
            lab(b, text, "hint", fg=C["good"] if ok else C["bad"], wrap=520).pack(anchor="w", pady=(10, 0))

    def _export(self, b):
        lab(b, "匯出與重設", "h3").pack(anchor="w")
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(8, 0))
        ttk.Button(row, text="匯出 KOL 資料（CSV）",
                   command=lambda: self._save("kol_data_export.csv", kols_to_csv(self.app.state.kols), "csv")).pack(side="left", padx=(0, 8))
        btn = ttk.Button(row, text="匯出結案紀錄（CSV）",
                         command=lambda: self._save("campaign_results.csv", campaigns_to_csv(self.app.state.campaigns), "csv"))
        btn.pack(side="left")
        if not self.app.state.campaigns:
            btn.state(["disabled"])
        row = tk.Frame(b, bg=C["surface"])
        row.pack(anchor="w", pady=(16, 0))
        ttk.Button(row, text="還原範例 KOL", style="Danger.TButton", command=self._reset_kols).pack(side="left", padx=(0, 8))
        ttk.Button(row, text="重設模型與結案紀錄", style="Danger.TButton", command=self._reset_model).pack(side="left")

    def _bench(self, b):
        lab(b, "平台基準（評分依據）", "h3").pack(anchor="w", pady=(0, 4))
        rows = [[PLAT_LABEL[p], pct(BENCH[p]["er"], 1), pct(BENCH[p]["reach"], 0), f"NT${BENCH[p]['cpm']}", pct(BENCH[p]["ctr"], 1)]
                for p in PLATFORMS]
        table(b, ["平台", "互動率", "觀看／粉絲", "每千次觀看", "點擊率"], rows, num_cols=(1, 2, 3, 4)).pack(anchor="w", fill="x")
        lab(b, "各面向原始分以「達到平台基準 = 50 分」換算，上限 100。這些基準是原型用的假設值，正式版應該用業界報告或歷史資料替換。"
            "互動率＝（讚＋留言）÷ 粉絲數；YouTube 改用 ÷ 平均觀看，因為訂閱的人不會每支影片都看。",
            "hint", wrap=520).pack(anchor="w", pady=(10, 0))

    def _weights(self, b):
        lab(b, "各目標的權重", "h3").pack(anchor="w", pady=(0, 4))
        rows = [[g["label"]] + [f"{round(g['w'][k] * 100)}%" for k in PARTS] for g in GOALS.values()]
        table(b, ["目標"] + [PART_LABEL[k] for k in PARTS], rows, num_cols=(1, 2, 3, 4)).pack(anchor="w", fill="x")
        lab(b, "綜合分 = 各面向分數 × 權重的總和，再扣掉風險分數的一半。", "hint").pack(anchor="w", pady=(10, 0))

    def _removed(self, b):
        st = self.app.state
        lab(b, "已刪除的 KOL", "h3").pack(anchor="w")
        lab(b, "之後匯入 CSV 時會自動略過這些人。", "hint").pack(anchor="w")
        if not st.removed:
            lab(b, "目前沒有。在「KOL 排名」頁點開任一位，可以刪除不相關的 KOL。", "hint", wrap=520).pack(anchor="w", pady=(8, 0))
            return
        rows = []
        for r in reversed(st.removed):
            rows.append([r["kol"]["name"], PLAT_LABEL.get(r["kol"]["platform"], r["kol"]["platform"]), r["date"],
                         lambda parent, key=r["key"]: ttk.Button(parent, text="還原", style="Small.TButton", command=lambda: self._restore_kol(key))])
        table(b, ["名稱", "平台", "刪除日期", ""], rows).pack(anchor="w", fill="x", pady=(8, 0))

    def _history(self, b):
        lab(b, "模型版本紀錄", "h3").pack(anchor="w", pady=(0, 4))
        rows = [[f"v{h['v']}", h["date"], h["note"]] for h in reversed(self.app.state.calib_history)]
        table(b, ["版本", "日期", "說明"], rows).pack(anchor="w", fill="x")

    # ---------- 動作 ----------
    def _save(self, name, content, kind):
        path = save_text(name, content, kind)
        if path:
            self.app.toast("已儲存 " + path)

    def _pick_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV 檔", "*.csv"), ("所有檔案", "*.*")])
        if not path:
            return
        for enc in ("utf-8-sig", "cp950"):
            try:
                with open(path, encoding=enc) as f:
                    text = f.read()
                break
            except UnicodeDecodeError:
                continue
        else:
            self.app.toast("讀不懂這個檔案的編碼，請存成 UTF-8 的 CSV")
            return
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)

    def _do_import(self):
        text = self.txt.get("1.0", "end-1c")
        ok, msg = import_csv(self.app.state, text, self.v_mode.get())
        self.import_msg = (msg, ok)
        if ok or msg.startswith("匯入"):
            self.app.persist()
            self.app.render_all()
        else:
            self.render()

    def _restore(self):
        path = filedialog.askopenfilename(filetypes=[("JSON 檔", "*.json"), ("所有檔案", "*.*")])
        if not path:
            return
        with open(path, encoding="utf-8-sig") as f:
            pack, err = AppState.read_backup(f.read())
        if err:
            self.backup_msg = (err, False)
            self.render()
            return
        st = pack["state"]
        when = pack.get("exportedAt", "未知時間")
        extra = sum(len(v) for v in (st.get("poolExtra") or {}).values())
        if not messagebox.askyesno("匯入全部資料", f"要用這個備份取代目前這台電腦的所有資料嗎？\n\n備份時間：{when}\nKOL：{len(st['kols'])} 位\n"
                                   f"結案紀錄：{len(st.get('campaigns') or [])} 筆\n資料庫新增帳號：{extra} 個\n\n目前的資料會被覆蓋。"):
            return
        self.app.state.apply_backup(pack)
        self.backup_msg = (f"已還原 {when} 的備份：KOL {len(self.app.state.kols)} 位、結案紀錄 {len(self.app.state.campaigns)} 筆、"
                           f"資料庫新增帳號 {extra} 個。", True)
        self.app.persist()
        self.app.render_all()
        self.app.tabs["instagram"].render_pool()
        self.app.toast("已還原備份")

    def _restore_kol(self, key):
        k = self.app.state.restore_kol(key)
        if k:
            self.app.persist()
            self.app.render_all()
            self.app.toast("已還原 " + k["name"])

    def _reset_kols(self):
        if messagebox.askyesno("還原範例 KOL", "把 KOL 資料換回範例資料？匯入的資料會被清除。"):
            self.app.state.reset_kols()
            self.app.persist()
            self.app.render_all()
            self.app.toast("已還原範例 KOL")

    def _reset_model(self):
        if messagebox.askyesno("重設模型", "清除所有結案紀錄，並把模型係數重設為 1？"):
            self.app.state.reset_model()
            self.app.persist()
            self.app.render_all()
            self.app.toast("已重設模型")
