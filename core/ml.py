"""機器學習（加分）：用 scikit-learn 線性迴歸，從訂閱數、互動率預測平均觀看數或報價。

觀看數、粉絲數、報價都是「右偏」分布（少數大 KOL 很大），所以先取對數再做迴歸。
不可 import tkinter。
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split

from .constants import PLATFORMS

TARGETS = {"avg_views": "平均觀看數", "price": "報價（元）"}
MIN_ROWS = 12


def to_dataframe(kols: list) -> pd.DataFrame:
    df = pd.DataFrame(kols)
    if df.empty:
        return df
    df = df[(df["followers"] > 0) & (df["avg_views"] > 0) & (df["price"] > 0)].copy()
    eng = df["avg_likes"] + df["avg_comments"]
    # 互動率的算法跟評分一致：YouTube 除以觀看數，其他平台除以粉絲數
    df["er"] = np.where(df["platform"] == "YouTube", eng / df["avg_views"], eng / df["followers"])
    df["reach"] = df["avg_views"] / df["followers"]
    df["cpm"] = df["price"] / df["avg_views"] * 1000
    return df


def _features(df: pd.DataFrame) -> pd.DataFrame:
    X = pd.DataFrame({"log_followers": np.log(df["followers"]),
                      "er": df["er"]}, index=df.index)
    for p in PLATFORMS:                     # 平台用 one-hot；IG 當對照組，所以略過
        if p != PLATFORMS[0]:
            X[f"is_{p}"] = (df["platform"] == p).astype(float)
    return X


def train(kols: list, target: str = "avg_views", seed: int = 42) -> dict:
    """訓練並評估。回傳 dict：model, columns, r2_test, mae_pct, coef, n, y_test, y_pred, names。"""
    if target not in TARGETS:
        raise ValueError("target 只能是 avg_views 或 price")
    df = to_dataframe(kols)
    if len(df) < MIN_ROWS:
        raise ValueError(f"資料太少（只有 {len(df)} 筆有效 KOL），至少要 {MIN_ROWS} 筆才能訓練")
    X, y = _features(df), np.log(df[target])
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, random_state=seed)
    model = LinearRegression().fit(X_tr, y_tr)
    pred = model.predict(X_te)
    actual_v, pred_v = np.exp(y_te), np.exp(pred)
    return {
        "model": model, "target": target, "columns": list(X.columns), "n": len(df),
        "r2_test": float(r2_score(y_te, pred)),                          # 對數尺度上的 R²
        "mae_pct": float(np.mean(np.abs(pred_v - actual_v) / actual_v)),  # 平均誤差百分比
        "coef": dict(zip(X.columns, model.coef_.tolist())), "intercept": float(model.intercept_),
        "y_test": actual_v.tolist(), "y_pred": pred_v.tolist(),
        "names": df.loc[y_te.index, "name"].tolist(), "platforms": df.loc[y_te.index, "platform"].tolist(),
        "n_train": len(X_tr), "n_test": len(X_te),
    }


def predict_one(result: dict, followers: float, er: float, platform: str) -> float:
    """給訂閱數、互動率、平台 → 預測值。"""
    row = {"log_followers": np.log(max(followers, 1)), "er": er}
    for p in PLATFORMS[1:]:
        row[f"is_{p}"] = 1.0 if platform == p else 0.0
    X = pd.DataFrame([row])[result["columns"]]
    return float(np.exp(result["model"].predict(X)[0]))
