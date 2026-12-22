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
  - 實測 `value` 不穩定，用名稱雜湊。原價屋常改品名（10 天 109 次），改名後雜湊會變，所以另有 `data/aliases.json`（新雜湊 → 原 id）把歷史接回來；判斷規則在 `scraper/link.py`，寧可漏接不可錯接（v0.10.0）。
- `data/prices/<category_slug>.csv`：`ts,id,price`，只在價格變動（或首次出現）時寫一行。ts 用 ISO8601 +08:00。
- `data/latest.json`：最新完整狀態 `{fetched_at, items: [{id,name,category,price,prev_price,flags}]}`，前端主要讀這個。
- 解析：`$old↘$new` / `$old↗$new` 取新價、記 prev；旗標：熱賣、`▼下殺到 <date>`、◆、★。非商品的 option（分類標題、分隔線、「請選擇」）要排除。

## 2. 防呆
- 品項數或分類數比上次掉 >20% → workflow 失敗、不寫 data，開/更新 `scraper-broken` Issue。
- 單品單次變動 >60% → 照記，但 `flags` 加 `suspect`，不觸發通知。

## 3. 功能規格
1. 找零件：近 7 天降價／漲價（`movers.json`）、搜尋、分類瀏覽；商品頁畫歷史曲線、標記錄以來最低/最高與現價的位置、30 日漲跌。
2. 降價通知：`config/watchlist.yml`（`id` 或 `match` 正規式 + `target`）。跌破目標價 → 開 GitHub Issue（label `price-alert`）。可選 LINE Messaging API push（`LINE_CHANNEL_ACCESS_TOKEN`/`LINE_USER_ID` secrets 存在才啟用；LINE Notify 已停用；免費每月 200 則，同次多筆合併一則）。同品項 24h 內不重複。
3. 整機配單估價：`config/builds.yml`，零件寫 `id` 或 `match`（取符合者最低價）。內建「我的 2025 主機」：
   Ryzen 5 9600X / ASUS B650M-AYW WIFI / Kingston FURY Beast DDR5-6000 16G×2 (KF560C30BBEK2-32) / Kingston NV3 2TB /
   ASUS DUAL RTX 4060 Ti 8G / ASUS A31 機殼 / SilverStone 1200W 白金 / Thermalright Burst Assassin 120；
   已下架的零件用 `fallback` 指定替代品（目前：RTX 5060 Ti 8G、1200W 白金的最低價），搭購價計入（整台一起買）。
   2025 年初購入總價 NT$38,467。頁面顯示「現在重組價 vs 當初」與各零件現價。
4. 行情指數（全分類）：兩層，不需要人工挑參考品。
   - **A. 同款連鎖指數（所有分類）**：每次抓取，取「上次與這次都在架」的同一品項，算價格比 p_t/p_{t-1}，取**幾何平均**，與前值連乘（連鎖 Jevons 指數）；起始日 = 100。上下架不影響（只比同款）；`suspect` 的價格當期不算，下次跟最後一個正常價比；當期同款數 < 5 則該期記為無資料。
     - v0.10.0 以前用中位數，是規格錯誤：原價屋每次只調少數品項，單期中位數恆為 1，指數永遠停在 100（全部商品陸續漲 30% 也一樣）。
   - **B. 單位化行情（可解析規格的分類）**：DRAM（DDR5 / DDR4 分開，每 GB 中位數；另列 16G×2 套條）、SSD（NVMe / SATA，每 GB；另列 1TB、2TB）、HDD（每 TB）、GPU（解析晶片型號如 4060 Ti 8G / 5070 Ti，各晶片家族中位數）、CPU（同型號盒裝/散裝取最低）。
     - 「任搭價」「限搭機」這類要搭購的價格只在沒有一般價時才用，並標示出來；不可以當成下架（v0.10.0）。
     - 漲跌用同一批品項的連鎖幾何平均（`idx`），不用中位數的變化：多上架一張貴的卡，中位數會動，但沒有任何商品漲價。
   - 頁面註明：同款指數看不到「新世代換代」帶來的隱含漲跌；DRAM/SSD 是零售行情不是合約價。

## 4. PR 切分（stacked）
| PR | 內容 | 版本 |
|---|---|---|
| 1 | scaffold（VERSION/CHANGELOG/requirements/pytest）、parser + fixture + 單元測試、`python -m scraper.fetch --dry-run` 印出摘要 | 0.1.0 |
| 2 | Actions cron、change-log 寫入、防呆＋自動開 Issue | 0.2.0 |
| 3 | 前端：搜尋、品項走勢圖、Pages 部署 workflow | 0.3.0 |
| 4 | watchlist 降價通知 | 0.4.0 |
| 5 | 整機配單估價頁 | 0.5.0 |
| 6 | 行情指數頁（全分類同款指數 + DRAM/SSD/HDD/GPU/CPU 單位化行情） | 0.6.0 |
| 7 | PWA（manifest、圖示、service worker 離線快取）＋ ntfy 推播通知（從 `main` 開分支） | 0.7.0 |
| 8 | 現價在歷史中的位置 | 0.8.0 |
| 9 | 調價件數、樣本警示、分類修正 | 0.9.0 |
| 10 | 改名接回歷史、指數改幾何平均、搭購價標示、配單替代品、近 7 天調價清單 | 0.10.0 |
| 11 | 價位標籤重訂、搜尋、清單箭頭、部署重試 | 0.11.0 |
| 12 | UI 改版 | 0.12.0 |

## 5. 風險
- 歷史從上線當天開始累積，無回補。
- GitHub cron 可能延遲；60 天無 commit 的 repo 排程會被停（資料 commit 會維持活躍）。
- 只有原價屋單一通路；保留 `scraper/sources/` 結構方便日後加 PChome。
