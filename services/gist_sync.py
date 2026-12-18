"""雲端同步：把資料存在使用者 GitHub 帳號裡的私人 Gist。

格式跟網頁版完全相同（同一個 Gist 說明、同一個檔名、同一種資料包），
所以網頁版和桌面版貼同一把 GitHub 權杖，就會讀寫同一份資料。
資料包：{"app": "kol-decision", "version": 1, "ts": 毫秒時間, "device": 裝置名稱, "state": {...}}
"""
import json
import platform

from .http import NetworkError, get_json, get_text

GH_API = "https://api.github.com/"
GH_DESC = "kol-decision-sync（KOL 合作決策輔助系統的同步資料，請勿刪除）"
GH_FILE = "kol-data.json"


class SyncError(Exception):
    pass


def device_name():
    return {"Windows": "Windows 桌面版", "Darwin": "Mac 桌面版"}.get(platform.system(), "桌面版")


class GistSync:
    def __init__(self, token):
        self.token = token.strip()
        self.gist_id = None

    def _call(self, path, method="GET", body=None):
        try:
            status, d, _ = get_json(GH_API + path, method=method, body=body,
                                    headers={"Accept": "application/vnd.github+json", "Authorization": "Bearer " + self.token})
        except NetworkError as e:
            raise SyncError("連不到 GitHub，請確認網路。") from e
        if status == 401:
            raise SyncError("GitHub 權杖不正確或已過期，請重新產生。")
        if status == 403 or (status == 404 and path.startswith("gists") and method != "GET"):
            raise SyncError("這把權杖沒有 Gist 權限，產生時要勾選「gist」。")
        if status >= 400:
            raise SyncError("GitHub 錯誤：" + str(d.get("message") or status))
        return d

    def _read(self, g):
        f = (g.get("files") or {}).get(GH_FILE)
        if not f:
            return None
        txt = f.get("content")
        if f.get("truncated") or txt is None:
            try:
                txt = get_text(f["raw_url"])
            except NetworkError as e:
                raise SyncError("連不到 GitHub，請確認網路。") from e
        try:
            pack = json.loads(txt)
        except ValueError:
            return None
        if not isinstance(pack, dict) or not isinstance((pack.get("state") or {}).get("kols"), list):
            return None
        return pack

    def find(self, saved_id=None):
        """找到同步用的 Gist，回傳裡面的資料包（沒有就回傳 None）。"""
        if saved_id:
            try:
                g = self._call("gists/" + saved_id)
                if GH_FILE in (g.get("files") or {}):
                    self.gist_id = g["id"]
                    return self._read(g)
            except SyncError as e:
                if "權杖" in str(e):
                    raise
        for page in range(1, 6):
            lst = self._call(f"gists?per_page=100&page={page}")
            hit = next((g for g in lst if g.get("description") == GH_DESC and GH_FILE in (g.get("files") or {})), None)
            if hit:
                self.gist_id = hit["id"]
                return self._read(self._call("gists/" + hit["id"]))
            if len(lst) < 100:
                break
        return None

    def pull(self):
        if not self.gist_id:
            return None
        return self._read(self._call("gists/" + self.gist_id))

    def push(self, pack):
        content = json.dumps(pack, ensure_ascii=False)
        if self.gist_id:
            self._call("gists/" + self.gist_id, "PATCH", {"files": {GH_FILE: {"content": content}}})
        else:
            g = self._call("gists", "POST", {"description": GH_DESC, "public": False, "files": {GH_FILE: {"content": content}}})
            self.gist_id = g["id"]
