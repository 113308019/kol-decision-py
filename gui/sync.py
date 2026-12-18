"""雲端同步的畫面邏輯：連線、自動上傳、定時下載、衝突時詢問使用者。

跟網頁版共用同一個 GitHub 私人 Gist，所以兩邊貼同一把權杖就會讀寫同一份資料。
連網都在背景執行緒，結果交回畫面執行緒處理。
"""
import time
from datetime import datetime
from tkinter import messagebox

from services.gist_sync import GistSync, device_name

PULL_EVERY_MS = 60_000      # 每分鐘檢查一次雲端有沒有更新
PUSH_DELAY_MS = 2500        # 修改後等 2.5 秒再上傳（連續修改只傳一次）


def _stamp():
    return datetime.now().strftime("%H:%M")


class SyncController:
    def __init__(self, app):
        self.app = app
        self.api = None
        self.busy = False
        self.pending = False
        self._job = None
        self.msg = ("", None)
        self.on_msg = None          # 資料與模型分頁註冊的更新函式

    # ---------- 狀態 ----------
    @property
    def connected(self):
        return bool(self.api and self.api.gist_id)

    def _meta(self, **kw):
        if kw:
            self.app.config.update({f"gh_{k}": v for k, v in kw.items()})
            self.app.save_config()
        return self.app.config.get("gh_gist"), self.app.config.get("gh_synced", 0)

    def _status(self, text, ok=None, header=None):
        self.msg = (text, ok)
        if self.on_msg:
            self.on_msg()
        if header:
            self.app.sync_label.configure(text=header)

    def _pack(self):
        pack = self.app.state.to_backup()
        pack["device"] = device_name()
        return pack

    # ---------- 開始、連線、停止 ----------
    def start(self):
        """程式開啟時：有記住的權杖就自動連線。"""
        if self.app.config.get("gh_token"):
            self.connect(self.app.config["gh_token"], auto=True)
        self.app.root.after(PULL_EVERY_MS, self._tick)

    def connect(self, token, auto=False):
        token = (token or "").strip()
        if not token:
            if not auto:
                self._status("請先貼上 GitHub 權杖。", False)
            return
        self._status("連線中…")
        api = GistSync(token)
        saved_gist, _ = self._meta()
        self.busy = True

        def done(pack):
            self.busy = False
            self.api = api
            self._after_connect(pack, auto)
            self.app.tabs["data"].render()   # 顯示「立即同步」「停止同步」按鈕

        def fail(e):
            self.busy = False
            self.api = None
            self._status(str(e), False, "同步失敗，資料先存在這台電腦" if auto else None)

        self.app.run_bg(lambda: api.find(saved_gist), done, fail)

    def _after_connect(self, pack, auto):
        st = self.app.state
        local = st.ts or 0
        _, synced = self._meta()
        if not self.api.gist_id:
            # 雲端還沒有資料：建立 Gist，上傳這台電腦的資料
            if not st.ts:
                st.touch()
                st.save()
            self._push(first=True)
            return
        self._meta(gist=self.api.gist_id)
        if pack and pack["ts"] > local and (local <= synced or not auto):
            when = datetime.fromtimestamp(pack["ts"] / 1000).strftime("%Y/%m/%d %H:%M")
            kols, camps = len(pack["state"]["kols"]), len(pack["state"].get("campaigns") or [])
            if auto or local <= synced or messagebox.askyesno(
                    "雲端有資料", f"雲端有 {when}（{pack.get('device') or '另一台裝置'}）的資料：KOL {kols} 位、結案紀錄 {camps} 筆。\n\n"
                                  "要改用雲端的資料嗎？按「否」會用這台電腦的資料覆蓋雲端。"):
                self._apply(pack, "已載入雲端資料")
            else:
                st.touch()
                st.save()
                self._push()
                return
        elif pack is None or local > pack["ts"]:
            self._push()
            return
        else:
            self._meta(synced=pack["ts"])
        self._status(f"已連線，資料存在你 GitHub 的私人 Gist。之後每次修改都會自動同步（{_stamp()}）", True,
                     f"已同步到 GitHub（{_stamp()}）")

    def stop(self):
        self.api = None
        if self._job:
            self.app.root.after_cancel(self._job)
            self._job = None
        self.app.config.pop("gh_token", None)
        self._meta(gist=None, synced=0)
        self._status("已停止同步，資料只存在這台電腦。雲端的 Gist 還在，之後重新連線就能再用。", None,
                     "資料存在這台電腦（data 資料夾）")

    # ---------- 下載 ----------
    def _tick(self):
        if self.connected and not self.busy:
            self.pull(silent=True)
        self.app.root.after(PULL_EVERY_MS, self._tick)

    def pull(self, silent=False):
        if not self.connected or self.busy:
            return
        self.busy = True
        api = self.api

        def done(pack):
            self.busy = False
            st = self.app.state
            local = st.ts or 0
            _, synced = self._meta()
            if pack and pack["ts"] > synced and pack["ts"] > local:
                if local > synced and not messagebox.askyesno(
                        "雲端有更新", "雲端有另一台裝置更新的資料，這台電腦也有還沒同步的修改。\n\n"
                                     "按「是」改用雲端的資料（這台的修改會被取代）；按「否」保留這台的資料並上傳到雲端。"):
                    self._push()
                    return
                self._apply(pack, "" if silent else f"已載入雲端最新資料（{pack.get('device') or '另一台裝置'}）")
            elif local > synced:
                self._push()
                return
            self._status(f"已同步，{_stamp()}", True, f"已同步到 GitHub（{_stamp()}）")

        def fail(e):
            self.busy = False
            self._status(str(e), False)

        self.app.run_bg(api.pull, done, fail)

    def _apply(self, pack, toast):
        st = self.app.state
        st.apply_backup(pack)
        st.ts = pack["ts"]
        st.save()                      # 直接存檔，不更新修改時間，避免又傳回雲端
        self._meta(synced=pack["ts"])
        self.app.render_all()
        self.app.tabs["instagram"].render_pool()
        if toast:
            self.app.toast(toast)

    # ---------- 上傳 ----------
    def schedule(self):
        """資料有修改時呼叫：等一下再上傳。"""
        if not self.connected:
            return
        if self._job:
            self.app.root.after_cancel(self._job)
        self._job = self.app.root.after(PUSH_DELAY_MS, self._push)

    def _push(self, first=False):
        self._job = None
        if not self.api:
            return
        if self.busy:
            self.pending = True
            return
        self.busy = True
        api, pack = self.api, self._pack()
        ts = pack["ts"] or int(time.time() * 1000)

        def done(_):
            self.busy = False
            self._meta(gist=api.gist_id, synced=ts)
            if first:
                self._status("已建立雲端同步空間，這台電腦的資料已上傳。網頁版或其他電腦貼上同一把權杖就會自動載入。", True,
                             f"已同步到 GitHub（{_stamp()}）")
            else:
                self._status(f"已同步，{_stamp()}", True, f"已同步到 GitHub（{_stamp()}）")
            if self.pending:
                self.pending = False
                self._push()

        def fail(e):
            self.busy = False
            self._status(f"同步失敗：{e}（資料先存在這台電腦）", False, "同步失敗，資料先存在這台電腦")

        self.app.run_bg(lambda: api.push(pack), done, fail)
