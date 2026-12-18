"""連網用的小工具（只用 Python 內建的 urllib，不用另外安裝套件）。"""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request


class NetworkError(Exception):
    """連不到網路或伺服器。"""


def _ssl_context():
    try:
        import certifi  # 有裝 certifi 就用它的憑證（Mac 比較不會出錯）
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


_CTX = _ssl_context()


def get_json(url, params=None, headers=None, timeout=30, method="GET", body=None):
    """送出請求，回傳 (HTTP 狀態碼, JSON 內容, 回應標頭)。body 是 dict 時會轉成 JSON 送出。"""
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    headers = {"User-Agent": "kol-decision-py", **(headers or {})}
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
            body = r.read().decode("utf-8")
            return r.status, _parse(body), dict(r.headers)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return e.code, _parse(body), dict(e.headers or {})
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError) or "CERTIFICATE" in str(e.reason):
            raise NetworkError("SSL 憑證驗證失敗。Mac 使用者請到「應用程式 → Python」資料夾執行 Install Certificates.command，"
                               "或執行 pip install certifi。") from e
        raise NetworkError(str(e.reason)) from e
    except (TimeoutError, OSError) as e:
        raise NetworkError(str(e)) from e


def get_text(url, timeout=30):
    """下載純文字（例如 Gist 太大時的原始檔）。"""
    req = urllib.request.Request(url, headers={"User-Agent": "kol-decision-py"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
            return r.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise NetworkError(str(e)) from e


def _parse(body):
    try:
        return json.loads(body)
    except ValueError:
        return {}
