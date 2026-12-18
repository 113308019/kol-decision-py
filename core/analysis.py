"""資料分析（pandas）：比較各類別、各平台的平均 CPM 與互動率。不可 import tkinter。"""
import pandas as pd

from .ml import to_dataframe


def by_group(kols: list, group: str) -> pd.DataFrame:
    """group = 'category' 或 'platform'。回傳：人數、平均互動率、平均 CPM、平均報價、平均粉絲。"""
    df = to_dataframe(kols)
    if df.empty:
        return pd.DataFrame()
    out = (df.groupby(group)
             .agg(人數=("name", "count"), 平均互動率=("er", "mean"), 平均CPM=("cpm", "mean"),
                  中位數CPM=("cpm", "median"), 平均報價=("price", "mean"), 平均粉絲=("followers", "mean"))
             .round({"平均互動率": 4, "平均CPM": 0, "中位數CPM": 0, "平均報價": 0, "平均粉絲": 0}))
    return out.sort_values("平均CPM")


def category_platform_pivot(kols: list, value: str = "cpm") -> pd.DataFrame:
    """類別 × 平台 的平均 value（cpm 或 er）樣表，給熱力圖用。"""
    df = to_dataframe(kols)
    if df.empty:
        return pd.DataFrame()
    return df.pivot_table(index="category", columns="platform", values=value, aggfunc="mean")
