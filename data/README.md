# data/

由 `.github/workflows/scrape.yml`（`python -m scraper.update`）自動產生，請勿手動編輯。

| 檔案 | 內容 |
|---|---|
| `latest.json` | 最新完整狀態：`fetched_at`、`categories[{name,slug,count}]`、`items[{id,name,category,group,price,prev_price,our_prev_price,changed_at,flags}]` |
| `items.json` | 目錄：`{id: {name, category, first_seen, last_seen, active}}`（`last_seen` 是最後一次「有寫入」的時間） |
| `categories.json` | 分類名稱 → 穩定 ASCII slug |
| `prices/<slug>.csv` | `ts,id,price`，只在首次出現或價格變動時寫一行；ts 為 ISO8601 +08:00 |
| `renames.json` | 可能的改名配對（同分類、正規化名稱相似度 ≥ 0.9），只記錄不合併 |

`prev_price`：原價屋自己標的 ↗/↘ 前價；沒標時是本專案上次記錄到的不同價格（`our_prev_price`）。
`flags` 含 `suspect` 表示該次價格變動 >60%，可能是誤植，不觸發通知。

## index/（`python -m scraper.market`，行情指數）

| 檔案 | 內容 |
|---|---|
| `index/chain.csv` | `ts,category,matched,ratio,index`：同款連鎖指數，每次抓取每個分類一行。`matched` 是上次與這次都在架的同款數，`ratio` 是漲跌比中位數；同款 < 5 時 `ratio`、`index` 留空（該期無資料） |
| `index/unit.csv` | `ts,series,value,n`：單位化行情，只在數值或樣本數變動時寫一行；`value` 留空、`n` = 0 表示該序列已無在架品項 |
| `index/series.json` | 序列說明：`{series: {label, group, unit, stat}}`，`stat` 是 `median` 或 `min` |
| `index/state.json` | 上次處理的抓取（時間、各品項價格、指數值），供下次計算用；不部署到網站 |

