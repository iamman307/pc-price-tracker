# pc-price-tracker

原價屋零件價格追蹤：走勢、降價通知、配單估價、DRAM/SSD 行情指數。規格見 docs/PLAN.md。

## 開發

```sh
pip install -r requirements.txt
pytest
python -m scraper.fetch --dry-run              # 抓一次原價屋並印出摘要（不寫檔）
python -m scraper.fetch --from-file page.html  # 解析存下來的頁面（原始 Big5 bytes）
python -m scraper.update --from-file page.html --data-dir /tmp/data  # 用存下的頁面跑一次資料更新
node --test tests/js/*.test.js                   # 前端計算函式的單元測試（pytest 也會跑）
python -m scraper.notify --dry-run              # 依 config/watchlist.yml 檢查降價（不送出）
python -m scraper.builds --dry-run              # 依 config/builds.yml 估價（不寫檔）
python -m scraper.market --dry-run              # 計算行情指數（不寫檔）
python scripts/make_fixture.py page.html tests/fixtures/coolpc_trimmed.html  # 重建測試 fixture
```

## 資料更新

`.github/workflows/scrape.yml` 每天 UTC 02:17、10:17（台灣約 10:17、18:17）執行 `python -m scraper.update`，
有變動才 commit 到 `data/`。格式見 [`data/README.md`](data/README.md)。

## 網站

`site/` 是純靜態網頁（無 build），`.github/workflows/pages.yml` 會把 `site/` 和 `data/` 一起部署到 GitHub Pages，
每次 `scrape` 成功後也會重新部署；部署時另外寫一個 `data/checked.json`（最近一次成功檢查的時間，不進 repo）。
只推 `data/` 的 commit 不會觸發部署，要手動跑「Actions → pages → Run workflow」。本機預覽：

```sh
mkdir -p /tmp/www && cp -R site/. /tmp/www/ && cp -R data /tmp/www/data && python -m http.server -d /tmp/www 8000
```

> GitHub Pages 在免費方案需要 repo 是 public；第一次使用要到 Settings → Pages 把 Source 設成「GitHub Actions」。

三個頁面，手機的切換鈕在下面：

- **找零件**（`index.html`）：近 7 天降價／漲價的商品、搜尋、依分類看全部商品。點進去是商品頁（`item.html`）：現價落在記錄以來最低和最高之間的哪裡、走勢圖、每次調價。
- **行情**（`market.html`）：各分類走勢、各型號行情。點一列就在下面展開大圖。
- **我的主機**（`builds.html`）：現在重買一台要多少錢。

### 價位標籤

拿現價跟同一件商品自己的歷史比，用時間加權（撐 3 週的價格比撐 1 天的重要）。門檻在 `site/lib.js` 的 `PT.STANDING`：

| 標籤 | 條件 |
|---|---|
| 才記錄 N 天 | 記錄未滿 14 天，不判斷 |
| 持平 | 最高與最低差不到 2% |
| 接近最低 | 在最低價 1% 以內 |
| 偏貴 | 比現在貴的時間＋一半的同價時間 ≤ 25% |
| 平常價 | 其他，包括特價結束後恢復原價 |

## 降價通知

編輯 `config/watchlist.yml`。預設開 GitHub Issue（label `price-alert`，GitHub 會寄 email），
也可以加 LINE 或 ntfy 手機推播，設定步驟見 [`docs/NOTIFY.md`](docs/NOTIFY.md)。

ntfy 設好 `NTFY_TOPIC` secret 後，可以在「Actions → ntfy-test → Run workflow」送一則測試通知（手機上也能按）。

## 安裝成手機 App（PWA）

網站可以「加到主畫面」，之後像 App 一樣全螢幕開啟，離線時也能看上次載入的資料（畫面頂端會標示資料時間）。

- Android Chrome：開網站 → 右上角選單 →「安裝應用程式」（或「加到主畫面」）。
- iPhone Safari：開網站 → 下方「分享」→「加入主畫面」。

價格資料一律先從網路抓（4 秒沒回應或離線才用手機裡的快取），網頁本體則先用快取、背景更新。
快取名稱 `pcpt-v{VERSION}` 由 `pages.yml` 部署時從 `VERSION` 檔寫進 `sw.js`，升版後舊快取會自動清掉。
圖示用 `scripts/make_icons.py` 產生（`pip install -r requirements-dev.txt`）。

## 配單估價

編輯 `config/builds.yml`，網站「我的主機」頁會顯示各零件現價、合計與當初購入價的差額，以及每天的配單總價走勢。
原價屋沒賣的零件可以用 `fallback` 指定替代品，`purchase_price` 是每個零件當初花多少。

## 行情指數

網站「行情」頁有兩層，規格見 docs/PLAN.md §3.4：

- **各分類走勢**（同款連鎖指數）：只比上次與這次都在架的同一品項，取漲跌比的幾何平均連乘，起始 = 100。
- **型號行情**：DRAM（DDR5／DDR4 每 GB、16G×2 套條）、SSD（NVMe／SATA 每 GB、1TB、2TB）、HDD（每 TB）、
  GPU（各晶片家族中位數）、CPU（各型號最低價）。

頁面最下面的「怎麼算的」有說明：同款指數看不到新世代換代的隱含漲跌；DRAM/SSD 是零售行情不是合約價。

