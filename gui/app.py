"""主視窗：標題、六個分頁、提示訊息、背景工作。"""
import json
import os
import queue
import threading
import tkinter as tk

from core.storage import ROOT, AppState

from . import theme
from .theme import C, F

CONFIG_PATH = os.path.join(ROOT, "config.json")


class App:
    def __init__(self, root):
        self.root = root
        root.title("KOL 合作決策輔助系統")
        root.geometry("1320x880")
        root.minsize(1100, 700)
        theme.setup(root)

        self.state = AppState().load()
        self.config = self._load_config()
        self._q = queue.Queue()
        self._poll()

        # 標題列
        top = tk.Frame(root, bg=C["paper"], padx=24, pady=16)
        top.pack(fill="x")
        left = tk.Frame(top, bg=C["paper"])
        left.pack(side="left")
        tk.Label(left, text="KOL 合作決策輔助系統", font=F["h1"], fg=C["ink"], bg=C["paper"]).pack(anchor="w")
        tk.Label(left, text="輸入預算與行銷目標，看推薦哪些 KOL、為什麼，以及預期成效。", font=F["hint"], fg=C["muted"],
                 bg=C["paper"]).pack(anchor="w", pady=(2, 0))
        self.sync_label = tk.Label(top, text="資料存在這台電腦（data 資料夾）", font=F["hint"], fg=C["muted"], bg=C["paper"])
        self.sync_label.pack(side="right", anchor="s")

        from .sync import SyncController
        self.sync = SyncController(self)

        # 分頁列（跟網頁版一樣：文字分頁 + 底線）
        nav = tk.Frame(root, bg=C["paper"], padx=24)
        nav.pack(fill="x", pady=(8, 0))
        tk.Frame(root, bg=C["line"], height=1).pack(fill="x")
        self.body = tk.Frame(root, bg=C["paper"])
        self.body.pack(fill="both", expand=True)

        from .tab_analysis import AnalysisTab
        from .tab_data import DataTab
        from .tab_instagram import InstagramTab
        from .tab_ml import MLTab
        from .tab_ranking import RankingTab
        from .tab_recommend import RecommendTab
        from .tab_review import ReviewTab
        from .tab_youtube import YouTubeTab

        self.tabs, self.pages, self.nav_items = {}, {}, {}
        for key, title, cls in [("recommend", "推薦組合", RecommendTab), ("ranking", "KOL 排名", RankingTab),
                                ("review", "結案回填", ReviewTab), ("youtube", "YouTube 搜尋", YouTubeTab),
                                ("instagram", "Instagram 抓取", InstagramTab), ("data", "資料與模型", DataTab),
                                ("analysis", "資料分析", AnalysisTab), ("ml", "機器學習", MLTab)]:
            item = tk.Frame(nav, bg=C["paper"], cursor="hand2")
            item.pack(side="left", padx=(0, 4))
            text = tk.Label(item, text=title, font=F["bold"], fg=C["muted"], bg=C["paper"], padx=16, pady=10, cursor="hand2")
            text.pack()
            line = tk.Frame(item, bg=C["paper"], height=2)
            line.pack(fill="x")
            for w in (item, text):
                w.bind("<Button-1>", lambda e, k=key: self.go(k))
            self.nav_items[key] = (text, line)
            page = tk.Frame(self.body, bg=C["paper"])
            self.pages[key] = page
            self.tabs[key] = cls(self, page)
        self.current = None
        self.go("recommend")

        self._toast = tk.Label(root, font=F["body"], fg=C["paper"], bg=C["ink"], padx=18, pady=10)
        self._toast_job = None
        self.render_all()
        self.sync.start()

    # ---------- 共用 ----------
    def render_all(self):
        self.tabs["recommend"].fill_form()
        self.tabs["recommend"].render()
        self.tabs["ranking"].render()
        self.tabs["review"].render()
        self.tabs["data"].render()
        self.tabs["analysis"].render()
        self.tabs["ml"].render()

    def persist(self):
        """資料有修改：存檔，並排程上傳到雲端（有開同步的話）。"""
        self.state.touch()
        try:
            self.state.save()
        except OSError as e:
            self.toast(f"存檔失敗：{e}")
        self.sync.schedule()

    def toast(self, text):
        self._toast.configure(text=text)
        self._toast.place(relx=0.5, rely=1.0, y=-24, anchor="s")
        self._toast.lift()
        if self._toast_job:
            self.root.after_cancel(self._toast_job)
        self._toast_job = self.root.after(2600, self._toast.place_forget)

    def go(self, key):
        if self.current:
            self.pages[self.current].pack_forget()
        self.pages[key].pack(fill="both", expand=True, pady=(12, 0))
        self.current = key
        for k, (text, line) in self.nav_items.items():
            on = k == key
            text.configure(fg=C["ink"] if on else C["muted"])
            line.configure(bg=C["accent"] if on else C["paper"])

    # ---------- 背景工作（連網時畫面不會卡住） ----------
    def ui(self, fn):
        """從背景執行緒安排在畫面執行緒執行。"""
        self._q.put(fn)

    def _poll(self):
        try:
            while True:
                self._q.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(50, self._poll)

    def run_bg(self, work, done=None, fail=None):
        def runner():
            try:
                res = work()
            except Exception as e:  # noqa: BLE001  背景錯誤一律交回畫面處理
                if fail:
                    self.ui(lambda e=e: fail(e))
                return
            if done:
                self.ui(lambda: done(res))
        threading.Thread(target=runner, daemon=True).start()

    # ---------- 金鑰（勾選「記住」才存到 config.json） ----------
    def _load_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def save_secret(self, name, value, remember):
        if remember and value:
            self.config[name] = value
        else:
            self.config.pop(name, None)
        self.save_config()

    def save_config(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
