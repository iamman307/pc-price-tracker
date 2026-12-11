# Changelog

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本採 [SemVer](https://semver.org/lang/zh-TW/)。

## [0.2.0] - 2026-12-11
### Added
- `python -m scraper.update`：抓取（1 個 request）→ 解析 → 與 `data/latest.json` 比對 → 寫入 `data/`：
  - `prices/<slug>.csv`（`ts,id,price`，只寫首次出現或價格變動；ts 為 ISO8601 +08:00）
  - `items.json`（first_seen／last_seen／active）、`latest.json`（完整最新狀態，含分類 slug 與品項數）
  - `categories.json`（分類名稱 → 穩定 ASCII slug，例 `處理器 CPU` → `cpu`，無英文字的分類用 `cat-<hash>`）
  - `renames.json`：下架與新上架品項在同分類、正規化名稱相似度 ≥ 0.9 時記錄可能改名配對（只記錄不合併）；
    以 (id, 分類) 配對，也會抓到 PR1 已知限制「跨分類同名品第一筆下架、後一筆接手原 id」（`reason: id_reassigned`）。
- 防呆：品項數或分類數比上次掉 >20% → exit 2、不寫任何檔案；單品變動 >60% → `flags` 加 `suspect`（下一次執行自動清除）。
- 防呆：上次在架的 id 這次消失 >20%（疑似 `id_key` 規則或原價屋命名改變）→ exit 2、不寫任何檔案，避免所有價格歷史被當成下架＋新上架而斷掉。
- 改名偵測每個分類「下架 × 新上架」超過 2,000 組就略過並印 warning；比對前先用 `real_quick_ratio()`／`quick_ratio()` 過濾，大量變動時不會卡住。
- 沒有任何變動（價格、上下架、品名、旗標都沒變）就不寫檔，workflow 不會產生空 commit。
- `--from-file`、`--dry-run`、`--data-dir`、`--now` 參數；寫出 `GITHUB_OUTPUT`（`changed`／`price_changes`／`fetched_at`）。
- `.github/workflows/scrape.yml`：cron `17 2,10 * * *` + `workflow_dispatch`；`permissions: contents: write, issues: write`；
  有變動才 commit（訊息含時間與變動筆數）；失敗時開 `scraper-broken` Issue，已有未關閉的就留言。
- `data/README.md`：資料檔格式說明。
- 測試：上下架、只記變動、旗標變動、改名配對（含跨分類 id 接手）、>20% 防呆不寫檔、id 大量變動防呆（2 秒內 exit、不寫檔）、
  改名偵測上限、suspect、CLI 與 `GITHUB_OUTPUT`。

## [0.1.0] - 2026-12-11
### Added
- 專案骨架：`VERSION`、`CHANGELOG.md`、`requirements.txt`、`pytest.ini`。
- `scraper/sources/coolpc.py`：原價屋 evaluate.php 解析器（cp950 解碼、分類／OPTGROUP 群組／價格／`↗`/`↘` 前價／旗標 `◆`、`★`、`熱賣`、`下殺到 <時間>`、`酷幣N`、`任搭N`；排除 disabled 註記列與「共有商品」摘要列）。
- 品項 id = 正規化名稱（NFKC＋空白合併）的 sha1 前 10 碼；同分類同名同價的重複列合併，其他重名以「名稱|分類|群組」區分。
- 算 id 前先移除名稱中的促銷片段（`原價$N！`、`(原價$N)`、`現省$N`、`省$N`、`~送…~`／`~加送…`、結尾 `*送…`、`(贈…)`／`(限量贈…)`），避免原價屋改促銷字樣就換 id；顯示名稱不變。
- 售價 ≤ $10 的列（活動公告、安裝/搬運提醒等，實際都是 $1）不當成品項，改記在 `ParseResult.notices`；分類的 `item_count` 仍含這些列，以對齊網站「共有商品 N 樣」。
- `python -m scraper.fetch --dry-run`（單一 request）與 `--from-file PATH`，印出分類數、品項數與 10 筆範例。
- `scripts/make_fixture.py` 與裁切過的 Big5 測試 fixture（4 個分類），以及 pytest 單元測試。
