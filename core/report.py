"""把推薦結果匯出成 Excel 提案報告（可直接給品牌看）。不碰畫面。"""
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .constants import GOALS, PLAT_LABEL, RISK_LABEL
from .recommend import totals
from .scoring import reasons
from .utils import today


def _style(ws, widths=None):
    head = PatternFill("solid", fgColor="2346C4")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = head
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, col in enumerate(ws.columns, 1):
        longest = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(i, min(max(10, longest * 1.6), 60))
    ws.freeze_panes = "A2"


def export_excel(result, brief, path, name="KOL 合作提案"):
    """result 是 core.recommend.recommend() 的回傳值。"""
    t = totals(result["picked"])
    summary = pd.DataFrame([
        ("專案名稱", name),
        ("產出日期", today()),
        ("行銷目標", GOALS[brief["goal"]]["label"]),
        ("需求關鍵字", brief["keywords"]),
        ("平台", "、".join(PLAT_LABEL[p] for p in brief["platforms"])),
        ("總預算", brief["budget"]),
        ("預計花費", t["cost"]),
        ("剩餘預算", result["left"]),
        ("合作人數", len(result["picked"])),
        ("預期曝光", round(t["imp"])),
        ("預期點擊", round(t["clicks"])),
        ("預期轉換", round(t["conv"])),
        ("預估營收", round(t["rev"])),
        ("預估 ROI", f"{t['roi']:.0%}"),
        ("說明", "報價與受眾為估計值；預期成效依各平台基準與歷次結案資料校正計算，實際成效依活動內容而定。"),
    ], columns=["項目", "內容"])

    rows = []
    for rank, e in enumerate(result["picked"], 1):
        k, why = e["k"], reasons(e, brief)
        rows.append({
            "順位": rank, "名稱": k["name"], "帳號": "@" + k["handle"], "平台": PLAT_LABEL[k["platform"]], "分類": k["category"],
            "粉絲數": int(k["followers"]), "平均觀看": int(k["avg_views"]), "互動率": round(e["m"]["er"], 4),
            "報價": int(k["price"]), "綜合分": round(e["total"]), "風險": RISK_LABEL[e["m"]["level"]],
            "預期曝光": round(e["p"]["imp"]), "預期點擊": round(e["p"]["clicks"]), "預期轉換": round(e["p"]["conv"]),
            "預估 ROI": round(e["p"]["roi"], 3), "推薦理由": "；".join(why["good"]), "注意事項": "；".join(why["bad"]),
        })
    picked = pd.DataFrame(rows)

    full = pd.DataFrame([{
        "名稱": e["k"]["name"], "平台": PLAT_LABEL[e["k"]["platform"]], "分類": e["k"]["category"],
        "綜合分": round(e["total"]), "契合度": round(e["s"]["fit"]), "互動品質": round(e["s"]["er"]),
        "觸及效率": round(e["s"]["reach"]), "成本效益": round(e["s"]["cost"]),
        "風險分": e["m"]["risk"], "風險": RISK_LABEL[e["m"]["level"]], "報價": int(e["k"]["price"]),
    } for e in sorted(result["all"], key=lambda e: e["total"], reverse=True)])

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        summary.to_excel(xw, sheet_name="摘要", index=False)
        picked.to_excel(xw, sheet_name="推薦名單", index=False)
        full.to_excel(xw, sheet_name="全部 KOL 評分", index=False)
        for ws in xw.book.worksheets:
            _style(ws, {2: 50} if ws.title == "摘要" else None)
        ws = xw.book["推薦名單"]
        heads = {c.column: c.value for c in ws[1]}
        for r in ws.iter_rows(min_row=2):
            for c in r:
                h = heads[c.column]
                if h == "互動率":
                    c.number_format = "0.00%"
                elif h in ("粉絲數", "平均觀看", "報價", "預期曝光", "預期點擊"):
                    c.number_format = "#,##0"
                elif h == "預估 ROI":
                    c.number_format = "0%"
