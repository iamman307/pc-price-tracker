# data/

由 `.github/workflows/scrape.yml`（`python -m scraper.update`）自動產生，請勿手動編輯。

| 檔案 | 內容 |
|---|---|
| `latest.json` | 最新完整狀態：`fetched_at`、`categories[{name,slug,count}]`、`items[{id,name,category,group,price,prev_price,our_prev_price,changed_at,flags}]` |
| `items.json` | 目錄：`{id: {name, category, first_seen, last_seen, active}}`（`last_seen` 是最後一次「有寫入」的時間） |
| `categories.json` | 分類名稱 → 穩定 ASCII slug |
| `prices/<slug>.csv` | `ts,id,price`，只在首次出現或價格變動時寫一行；ts 為 ISO8601 +08:00 |
| `aliases.json` | 改名對照：`{新品名的雜湊: 沿用的原 id}`；同名商品分列兩個分類時鍵是 `雜湊@slug`。其他檔案只會出現原 id |
| `renames.json` | 改名紀錄：`linked: true` 已接回原本的歷史，`false` 只是像（換色、展示品、換型號…），沒有合併 |
| `builds.json` | 配單估價結果；`substitute: true` 是替代品，`last` 是原零件最後看到的價格 |
| `builds_history.csv` | `date,build,total,parts_found,parts_total,complete,substitutes`，每天每台一行 |

`prev_price`：原價屋自己標的 ↗/↘ 前價；沒標時是本專案上次記錄到的不同價格（`our_prev_price`）。
`flags` 含 `suspect` 表示該次價格變動 >60%，可能是誤植，不觸發通知。

欄位都從尾端增加，舊檔可能比較短：請照表頭讀，不要用位置。
`scripts/migrate_0_10.py` 可以從 git 歷史重建整個資料夾。

## index/（`python -m scraper.market`，行情指數）

| 檔案 | 內容 |
|---|---|
| `index/chain.csv` | `ts,category,matched,ratio,index,up,down,added,removed`：同款連鎖指數，每次抓取每個分類一行。`matched` 是上次與這次都在架的同款數，`ratio` 是漲跌比的幾何平均；同款 < 5 時 `ratio`、`index` 留空（該期無資料）。後四欄是漲、跌、新上架、下架件數 |
| `index/unit.csv` | `ts,series,value,n,kind,bundle_min,bundle_kind,idx`：單位化行情，任一欄變動時寫一行。`kind` 有值表示只剩搭購價（例：任搭價）；`bundle_min`／`bundle_kind` 是一般價之外最便宜的搭購價；`idx` 是同一批品項的連鎖幾何平均（首次 = 100），算漲跌用這欄；`value` 留空、`n` = 0 表示該序列已無在架品項 |
| `index/movers.json` | 現價跟 7 天前不同的在架品項：`{as_of, days, categories, items: [{id, name, category, kind, from, to, pct, at}]}`，跌最多的在前 |
| `index/series.json` | 序列說明：`{series: {label, group, unit, stat}}`，`stat` 是 `median` 或 `min` |
| `index/state.json` | 上次處理的抓取（時間、各品項價格、指數值），供下次計算用；不部署到網站 |

