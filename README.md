# KOL 合作決策輔助系統

程式設計概論期末專題。用 Python（tkinter）做的桌面程式：輸入預算與行銷目標，系統推薦 KOL 組合、說明原因、預估成效，合作結束後再用實際成效校正預測模型。

## 網頁版

不想安裝 Python 的話，可以直接用網頁版：https://113308019.github.io/kol-decision-py/
功能和桌面版相同，另外有「API 設定」分頁可以一次輸入 YouTube、Instagram、Gemini 的金鑰。網頁版的程式在 `docs/index.html`。

兩版的資料可以互通：用下面的「雲端同步」自動共用，或在網頁版「資料與模型 → 匯出全部資料」存成 .json，再到桌面版「資料與模型 → 匯入全部資料」選這個檔案（反過來也可以）。

## 怎麼執行（桌面版）

1. 安裝 Python 3.10 以上（建議從 python.org 下載，內建 tkinter）。
2. 下載這個專案，在專案資料夾打開終端機，輸入：

```
pip install -r requirements.txt
python main.py
```

Mac 可能要輸入 `pip3`、`python3`。沒有安裝套件也能開程式，只是「資料分析」「機器學習」和「匯出 Excel」需要 pandas、matplotlib、scikit-learn、openpyxl。

- 用 Homebrew 裝的 Python 如果出現 `No module named 'tkinter'`，執行 `brew install python-tk`。
- Mac 連 YouTube／Instagram 時如果出現 SSL 憑證錯誤，執行 `pip install certifi`。

## 八個分頁

| 分頁 | 功能 |
| --- | --- |
| 推薦組合 | 輸入預算、目標（曝光／互動／轉換）、需求關鍵字、受眾、轉換率、客單價，即時算出推薦的 KOL 組合和預期成效，推薦名單上可以取消勾選不要的人（其他人不動，空出的預算自動遞補下一位，付不起就不補），再存成專案或匯出 Excel 提案報告（摘要、推薦名單、全部 KOL 評分） |
| KOL 排名 | 依綜合分排序所有 KOL，點一列看指標、分數組成、風險檢查；同一人有 YouTube 和 IG 會並排比較 |
| 結案回填 | 輸入實際曝光、點擊、轉換，算預測誤差，再用結果校正各平台的預測係數 |
| YouTube 搜尋 | 用關鍵字呼叫 YouTube Data API 找台灣創作者，自動排除兒童、官方、簡體、音樂、新聞頻道 |
| Instagram 抓取 | 用 Meta 權杖查商業／創作者帳號，或從種子帳號的 @ 標註擴散找新的人 |
| 資料與模型 | CSV 匯入匯出、整包備份與還原、平台基準、各目標權重、已刪除的 KOL、模型版本紀錄 |
| 資料分析 | 用 pandas 依分類或平台分組，比較平均 CPM、互動率、人數，畫成長條圖 |
| 機器學習 | 用 scikit-learn 線性迴歸，從粉絲數、互動率、平台預測平均觀看數和報價；75% 訓練、25% 測試 |

## 資料夾結構

```
main.py              執行這個檔案開啟視窗
core/                計算（不碰畫面）
  constants.py         平台基準、權重、範例 KOL
  scoring.py           指標、風險、契合度、綜合分、預測
  recommend.py         推薦組合
  calibrate.py         結案回填與模型校正
  storage.py           讀寫資料、CSV 匯入匯出、備份
  analysis.py          資料分析（pandas）
  ml.py                機器學習（scikit-learn）
  report.py            匯出 Excel 提案報告（openpyxl）
  utils.py             共用小工具
services/            連網
  youtube_api.py       YouTube 搜尋
  instagram_api.py     Instagram 抓取、快取、額度管理
  textutil.py          判斷文字內容的規則
  http.py              送出網路請求
gui/                 畫面（tkinter）
  app.py               主視窗、分頁列
  tab_*.py             六個分頁
  widgets.py           共用元件（卡片、分數條、表格）
  charts.py            把 matplotlib 圖表放進視窗
  theme.py             顏色、字型
data/                程式自動存的資料（不會上傳 GitHub）
tests/test_core.py   計算核心的測試
```

## 互動率怎麼算

互動率＝（讚＋留言）÷ 粉絲數。YouTube 例外，改用（讚＋留言）÷ 平均觀看：訂閱的人不會每支影片都看，
用真實資料測試時，42 個 YouTube 頻道裡有 25 個（包含 Joeman、HowFun）會被誤判成「可能有假粉絲」，改用觀看數當分母後就正常了。

## 業配表現與跨類型創作者

只看內容主題會漏掉「很會做業配、但影片沒有固定類型」的創作者，所以系統另外衡量業配表現：

- **業配表現**：YouTube 搜尋時抓最近 30 支影片，用 YouTube API 的「含付費宣傳」標記（`paidProductPlacementDetails`），加上說明欄的「本影片由…贊助」「#合作」等字詞，找出業配影片。
  業配表現＝業配影片觀看的中位數 ÷ 一般影片觀看的中位數，1 代表業配不掉量。業配支數少時結果不穩，會往 1 拉回。
- **預期曝光**：業配影片的預期觀看＝平均觀看 × 業配表現，業配容易掉量的人預期成效會下修。
- **受眾契合路線**：需求關鍵字跟內容對不上，但至少有 2 支業配、業配不太掉量（調整後 ≥ 0.85），
  而且受眾性別與年齡契合至少 70%（滿分 40 拿 28 以上），就不直接排除，關鍵字項給基本分 30。推薦理由會標示「跨類型創作者」。
- 業配表現好會列為推薦理由；業配影片觀看不到一般影片 75% 時，會列在注意事項。

## 範例資料

內建 67 位 KOL（`core/constants.py`），全部是虛構的範例資料，其中 10 位有業配表現資料、3 位是跨類型創作者，只用來測試與示範，包含居家改造、寵物、理財等分類。真實資料請用「YouTube 搜尋」「Instagram 抓取」或 CSV 匯入。
只匯入真實資料時，「結案回填」的「載入範例」會改用目前需求推薦的前 5 位，實際成效是模擬的，名稱會標「模擬結案」。

## 雲端同步（網頁版和桌面版共用資料）

「資料與模型」分頁最上面可以貼 GitHub 權杖（只要勾 gist 權限）。資料會存到你 GitHub 帳號裡的一個私人 Gist，
網頁版的「雲端同步」用的是同一個 Gist，所以兩邊貼同一把權杖，就會自動共用同一份 KOL 名單、結案紀錄和校正後的模型。

- 修改後約 2.5 秒自動上傳；程式開著時每分鐘檢查一次雲端有沒有更新，也可以按「立即同步」
- 兩邊都有沒同步的修改時，會先問你要用哪一邊的資料
- 不同步的話，也可以用「匯出全部資料」「匯入全部資料」手動搬資料

## 資料存在哪裡

程式會自動把資料存在 `data/` 資料夾：`kols.csv`（KOL 名單）、`campaigns.csv`（結案紀錄）、`model.json`（合作條件、校正係數、模型版本）、`ig_state.json`（Instagram 快取與額度）。這些檔案每個人電腦上各自一份，已設定不會上傳 GitHub。要交換資料，用「資料與模型」頁的「匯出全部資料」。

API key 和權杖只有勾選「在這台電腦記住」才會存在 `config.json`，這個檔案也不會上傳 GitHub。

## 測試

```
python -m unittest discover tests
```
