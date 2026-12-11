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
