"""共用小工具：拆標籤、數字格式、日期、編號。"""
import math
import random
import re
import string
from datetime import date

_TAG_SPLIT = re.compile(r"[;；,，、/|\s]+")


def split_tags(text):
    """把「美妝、保養;彩妝」這類字串拆成清單。"""
    if isinstance(text, (list, tuple)):
        return [str(t).strip() for t in text if str(t).strip()]
    return [t.strip() for t in _TAG_SPLIT.split(str(text or "")) if t.strip()]


def clamp(x, lo=0, hi=100):
    return max(lo, min(hi, x))


def is_num(x):
    return isinstance(x, (int, float)) and math.isfinite(x)


def js_round(x):
    """跟 JavaScript 的 Math.round 一樣：.5 一律進位。"""
    return math.floor(x + 0.5)


def fmt(n):
    """整數加千分位，例如 12,345。"""
    if not is_num(n):
        return "—"
    return f"{js_round(n):,}"


def fmt_w(n):
    """大數字用萬、億表示，例如 15.2 萬。"""
    if not is_num(n):
        return "—"
    a = abs(n)
    if a >= 1e8:
        return _trim(f"{n / 1e8:.1f}") + " 億"
    if a >= 1e4:
        return _trim(f"{n / 1e4:.1f}") + " 萬"
    return f"{js_round(n):,}"


def _trim(s):
    return s[:-2] if s.endswith(".0") else s


def pct(x, d=1):
    if not is_num(x):
        return "—"
    return f"{x * 100:.{d}f}%"


def signed_pct(x, d=0):
    return ("+" if x >= 0 else "") + pct(x, d)


def uid():
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=8))


def today():
    return date.today().strftime("%Y-%m-%d")


def kol_key(k):
    """同一位 KOL 的識別：平台 + 帳號（沒有帳號就用名稱）。"""
    return f"{k.get('platform')}|{str(k.get('handle') or k.get('name') or '').lower()}"


def to_num(v, default):
    try:
        x = float(str(v).replace(",", "").strip())
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default
