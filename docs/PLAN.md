# PC 零件價格追蹤 — 開發計畫 v1（2026-12-11）

## 0. 決策摘要
| 項目 | 決定 |
|---|---|
| 資料來源 | 原價屋 `https://www.coolpc.com.tw/evaluate.php`（Big5，約 520 KB，單頁含全部分類） |
| 抓取 | GitHub Actions cron，每天 2 次（台灣約 10:17 / 18:17 → UTC `17 2,10 * * *`），每次 1 個 request，另可 `workflow_dispatch` |
| 儲存 | `data/`，只記價格變動（change-log），不存每日全量快照 |
| 前端 | `site/` 靜態網頁（vanilla JS + uPlot 或 Chart.js CDN），GitHub Pages，手機優先 |
| 功能 | ① 價格走勢 ② 降價通知 ③ 整機配單估價 ④ DRAM/SSD 行情指數 |

## 1. 資料模型
- `data/items.json`：`{id: {name, category, first_seen, last_seen, active}}`
  - id 優先用原價屋 `<option value>`；**先實測**它是否跨日穩定（同一商品 value 不變）。不穩定就用「正規化名稱」的短雜湊，並維護 `data/renames.json`。
- `data/prices/<category_slug>.csv`：`ts,id,price`，只在價格變動（或首次出現）時寫一行。ts 用 ISO8601 +08:00。
- `data/latest.json`：最新完整狀態 `{fetched_at, items: [{id,name,category,price,prev_price,flags}]}`，前端主要讀這個。
- 解析：`$old↘$new` / `$old↗$new` 取新價、記 prev；旗標：熱賣、`▼下殺到 <date>`、◆、★。非商品的 option（分類標題、分隔線、「請選擇」）要排除。

## 2. 防呆
- 品項數或分類數比上次掉 >20% → workflow 失敗、不寫 data，開/更新 `scraper-broken` Issue。
- 單品單次變動 >60% → 照記，但 `flags` 加 `suspect`，不觸發通知。

## 3. 功能規格
1. 價格走勢：搜尋＋分類篩選；品項頁畫歷史曲線、標歷史最低/最高、30 日漲跌。
2. 降價通知：`config/watchlist.yml`（`id` 或 `match` 正規式 + `target`）。跌破目標價 → 開 GitHub Issue（label `price-alert`）。可選 Telegram（`TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` secrets 存在才啟用）。同品項 24h 內不重複。
3. 整機配單估價：`config/builds.yml`，零件寫 `id` 或 `match`（取符合者最低價）。內建「我的 2025 主機」：
   Ryzen 5 9600X / ASUS B650M-AYW WIFI / Kingston FURY Beast DDR5-6000 16G×2 (KF560C30BBEK2-32) / Kingston NV3 2TB /
   ASUS DUAL RTX 4060 Ti 8G / ASUS A31 機殼 / SilverStone 1200W 白金 / Thermalright Burst Assassin 120；
   2025 年初購入總價 NT$38,467。頁面顯示「現在重組價 vs 當初」與各零件現價。
4. DRAM/SSD 指數：從名稱解析容量，算 DDR5 16G×2 套條、DDR4、NVMe 1TB、NVMe 2TB 的每 GB 中位數價格，第一天 = 100。頁面註明這是零售行情不是合約價。

## 4. PR 切分（stacked）
| PR | 內容 | 版本 |
|---|---|---|
| 1 | scaffold（VERSION/CHANGELOG/requirements/pytest）、parser + fixture + 單元測試、`python -m scraper.fetch --dry-run` 印出摘要 | 0.1.0 |
| 2 | Actions cron、change-log 寫入、防呆＋自動開 Issue | 0.2.0 |
| 3 | 前端：搜尋、品項走勢圖、Pages 部署 workflow | 0.3.0 |
| 4 | watchlist 降價通知 | 0.4.0 |
| 5 | 整機配單估價頁 | 0.5.0 |
| 6 | DRAM/SSD 行情指數頁 | 0.6.0 |

## 5. 風險
- 歷史從上線當天開始累積，無回補。
- GitHub cron 可能延遲；60 天無 commit 的 repo 排程會被停（資料 commit 會維持活躍）。
- 只有原價屋單一通路；保留 `scraper/sources/` 結構方便日後加 PChome。
