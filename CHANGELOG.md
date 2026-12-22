# Changelog

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本採 [SemVer](https://semver.org/lang/zh-TW/)。

## [0.13.0] - 2026-12-22
### Added
- 「我的主機」每個零件都寫當初買多少，跟現價比漲跌（`config/builds.yml` 的 `purchase_price`）。
  機殼和散熱器只知道合計，標成「當初和散熱器共 $2,679」（`purchase_with`）。各零件加起來跟總價對不上時會報錯。
### Changed
- 「我的主機」不再列原價屋最近一次調價：同一個價格下面有兩個百分比，會看成同一件事。點進商品頁還是看得到。

## [0.12.1] - 2026-12-22
### Fixed
- 清單裡的「原 $8,150」改成「調價前 $8,150」：那是原價屋最近一次調價之前的標價，在「我的主機」頁很容易看成當初購入價。
- Android 上品名的中文沒有變粗（只有英文數字是粗體），粗體改用 700。

## [0.12.0] - 2026-12-22
### Changed
- **版面重做**，手機優先。導覽移到畫面下方：找零件／行情／我的主機，按鈕都放大。
- **找零件**：一打開就是近 7 天降價（八大零件排前面、降最多的在前），可以切漲價或全部商品；分類改成一排按鈕。
  首頁不再一開始就下載 2 MB 的完整清單，搜尋或看全部商品時才載。搜尋後按返回會回到原本的清單。
- **品名拆開顯示**：粗體是品牌型號，灰字是規格，「任搭價／限搭機」變成價格旁的標籤。完整品名在商品頁最下面。
- **行情**：每個分類一列，附同一比例的小走勢圖、漲跌和調價次數；點一列，大圖就展開在下面（以前圖固定在最上面，點了像沒反應）。
  型號行情的走勢用同一批商品換算，不會因為多上架一張貴的卡就往上跳。比一般價便宜的搭購價另外列出。
- **我的主機**：直接寫出現在重買要多少、比當初貴多少；替代的零件寫明代替哪一款；每個零件有最近一次調價。
- **商品頁**：現價落在記錄以來最低和最高之間的哪裡，一眼看得到；圖表手指按住滑動可以讀每一天的價格，時間改 24 小時制，價格沒變時不再從 0 開始畫。
- 深色模式的狀態列改成跟頁面同色。
- 說明文字收進「怎麼算的」。
### Added
- `site/chart.js`：三個頁面共用的折線圖。
- 從「行情」的型號可以直接跳到那個型號的商品清單。
### Removed
- `PT.stats`、`PT.priceAt`、`PT.fmtMoves`、`PT.sampleWarning`、`PT.unitChange`（換成新的寫法）。

## [0.11.0] - 2026-12-22
### Fixed
- **價位標籤**：原本要 3 種以上價位才判斷，多數零件好幾週才動一次，CPU 會永遠沒有標籤；特價後恢復原價被標成「偏貴」；
  只差 0.3% 也標「偏貴」。新規則（記錄滿 14 天）：最高與最低差不到 2% 是「持平」、在最低價 1% 以內是「接近最低」、
  幾乎沒有更貴過才是「偏貴」，其餘是「平常價」。旁邊一律附最低、最高的價格和日期。
- **型號行情的漲跌**：中位數改看同一批品項的 `idx`，多上架一張貴的卡不再被當成漲價（RTX 5060 Ti 16G 曾顯示 +3.4%，實際沒調價）；
  CPU 直接比最低價，不再因為「樣本少」整頁都是「—」。
- **搜尋**：比對範圍加入分類與群組，中英文品牌互通（`Kingston`＝金士頓），`NVMe 2TB`、`顯示卡 5070`、`電源 1000W`、
  `ryzen 9600x` 不再是 0 筆；`5070 Ti` 不會找到「Edition」；先列零件，再列套裝機與筆電。
- **清單箭頭**：▲▼ 只給我們自己看到的調價，附幅度和日期。原價屋標示的前價不知道是哪天的，有 25 件方向是反的，改成灰字。
- 「最近變動」不再混入新上架。
- 改名前的 `item.html?id=` 連結會找到同一件商品。
- 網站部署失敗會自動再試兩次（12/21 失敗一次，網站停在舊資料 11 小時）。
### Added
- 頁尾改顯示「12/22 03:50 檢查過」：沒有調價時資料時間不會動，看起來像壞掉。超過 30 小時沒檢查會標示。
- `.github/workflows/tests.yml`：每個 PR 和推到 main 的程式都會自動跑測試。
### Changed
- GitHub Actions 元件升到 Node 24 的版本。

## [0.10.0] - 2026-12-22
### Fixed
- **改名不再斷歷史**：id 是品名雜湊，原價屋改一個字就變成新商品（10 天 109 次；12/15 一次斷掉 36 款 CPU 中的 35 款）。
  新增 `scraper/link.py` 與 `data/aliases.json`，同一次抓取中「消失」與「新出現」的品項符合嚴格條件就沿用原 id。
  換色、換型號、展示品、外箱微損、不同容量／軸體／尺寸都不接，有歧義也不接。
- **同款指數改用幾何平均**：原本的「單期中位數連乘」在每次只調少數品項時恆為 100，全部漲 30% 也不會動。
- **搭購價不再被當成下架**：任搭價、限搭機等改成標示。12/16 起 9600X、9800X3D 等 5 款 CPU 被誤報「已無在架」，RTX 5080／5090 從未出現。
  「任搭優惠中」「任搭到 12/27」是額外折扣，標價是一般價，恢復計入。
- 異常價格（suspect）改成下次跟最後一個正常價比較：更正的錯價不留痕跡，真的變價也不會漏算。
- 整個分類改名時沿用原本的 slug，歷史不會斷。
- 配單的「同分類最接近」不再推薦差太多的東西（9600X 曾推薦 14 萬的 Threadripper）。
### Added
- `unit.csv` 加 `kind,bundle_min,bundle_kind,idx` 欄；`idx` 是同一批品項的漲跌，不受上下架影響。
- `data/index/movers.json`：現價跟 7 天前不同的品項。
- 配單零件可設 `fallback`（替代品），並記錄原零件最後看到的價格；配單預設計入搭購價。
- `scripts/migrate_0_10.py`：用 git 歷史重播所有抓取、重建 `data/`。
### Removed
- 舊的「沒寫顯存」顯卡序列與 `retired` 標記（重建後不再需要）。

## [0.9.0] - 2026-12-16
### Added
- 鏈式指數旁補「這次有幾件在動」：連續幾天指數 100.0 時，分得出是真的沒動，還是漲跌剛好抵消、中位數沒動。
  - `data/index/chain.csv` 尾端新增 `up,down,added,removed` 四欄：同款中漲價、降價件數（價格沒變不計），
    以及新上架、下架件數。下架品項依 `data/items.json`＋`data/categories.json` 歸回原分類。
  - 向下相容：舊 chain.csv 讀進來只換標題列，舊資料列一字不動、新欄留空；標題不相容時拒絕寫入（`DataError`）。
    第一次抓取（沒有前一次）四欄留空。
  - 行情頁鏈式指數表新增「最近一次調價」欄（`↑N ↓M`，舊資料顯示「—」）；表格上方新增一行
    「最近一次抓取（時間）：全站 N 件調價、X 件漲、Y 件跌、Z 件新增、W 件下架」。用符號與文字表示，不只靠顏色。
  - 前端一律依標題取欄（`PT.movesOf`、`PT.fmtMoves`、`PT.chainSummary`、`PT.fmtChainSummary`）。
- 行情指數「樣本少」警示：序列最新一筆 n < 3 時，表格與圖表標題旁顯示「⚠ 樣本少（n=N）」，30 天漲跌改顯示「—」。
  門檻 `PT.MIN_SAMPLES = 3`（`PT.fewSamples`、`PT.sampleWarning`）。例：RX 9070 16G n 從 2 變 1、價格 29,445 → 32,890。

### Fixed
- 顯卡行情：名稱沒寫顯存的卡不再自成一條序列。
  - 只有一種顯存的晶片（例如 RTX 5070 只有 12G）查靜態表 `specs.SINGLE_VRAM_GB` 補上，併進同一序列；
    有多種顯存的晶片（RTX 3050、3060、5060 Ti、RX 9060 XT 等）名稱沒寫就不分類。
  - 名稱沒空格／連字號（`RX9060XT`、`RX9070GRE12G`）也能解析。
  - 只改行情分組，`id_key`、商品 id、`prices/*.csv` 都沒動。
  - 舊的無顯存序列在 `series.json` 標 `retired`，下一次抓取記一筆「無資料」後，行情頁就不再列出；歷史仍留在 `unit.csv`。
- 搭機價判斷加上「裝機價」；「裝機版」是獨立 SKU，不排除。
- HDD 每 TB 只取「傳統內接硬碟」，排除硬碟座、讀卡機、USB、外接、固態、SSD、隨身、NAS。

### Changed
- 搭機價規則只留一份：`scraper/match.py` 的 `BUNDLE_RE`，`specs.py` 改從那裡匯入。
- 測試：pytest 新增 chain 新欄、舊 chain.csv 相容、裝機價／裝機版、無空格顯卡名、無顯存處理、HDD 分類、retired 標記；
  `tests/js/market.test.js` 新增樣本少隱藏 30 天漲跌、舊資料顯示「—」、依標題取欄、最近一次抓取摘要。

## [0.8.0] - 2026-12-12
### Added
- 「現在價位在歷史區間的位置」：打開網站就能看出現在算便宜還是偏貴，不用自己讀折線圖。
  - `site/lib.js` 新增純函式 `PT.priceStanding(points, current, opts)`，回傳
    `{status, pctCheaper, min, median, max, since, nSamples, spanDays, levels}`。
    - **時間加權**：每個點的價格從它的時間點一直有效到下一個點（最後一點到現在）。商品 CSV 只記變動，
      一個價位撐 3 週和撐 1 天份量不同；行情指數 `unit.csv` 也用同一套邏輯。中位數也是時間加權。
    - `pctCheaper` = 過去「價格比現在高」的時間占比（0–100）；`status`：≥ 80 `low`（接近低點）、
      ≤ 20 `high`（偏貴）、其餘 `mid`（價位中等）。
    - 觀察未滿 14 天或不同價位少於 3 個 → `learning`（資料累積中），不給判斷、`pctCheaper` 為 `null`。
    - 排除 `suspect` 標記與 `value <= 0`／空值的點，連同它們生效的那段時間一起不計。
    - `opts.windowDays` 只看最近 N 天（預設全部歷史）；`opts.now` 指定現在時間（測試用）。
    - 門檻集中在 `PT.STANDING`；另有 `PT.standingLabel`（圖示＋文字）、`PT.fmtNT`（`NT$` 千分位）、`PT.fmtYMD`。
  - 行情頁（`market.html`／`market.js`）：DRAM、SSD、HDD、GPU、CPU 每個序列的現值旁加小標籤
    `▼ 接近低點`／`◆ 價位中等`／`▲ 偏貴`／`⏳ 資料累積中（已 N 天）`，有判斷時再列「比過去 X% 的時間便宜」；
    選中的序列在圖表上方顯示最低／中位／最高（`NT$`）與「歷史從 YYYY-MM-DD 開始記錄」。
    資料累積中不顯示最低／最高。限制說明補上判斷方式。
  - 商品頁（`item.html`／`item.js`）：現價下方加同樣的標籤與說明，註明「歷史從 YYYY-MM-DD 開始記錄」；
    有判斷時價格圖加兩條淡色虛線（歷史最低、歷史中位），資料累積中不畫。latest.json 標成 `suspect` 的最後一筆變動不計入歷史。
  - 標籤用圖示＋文字、不只靠顏色；淺色／深色模式各有對應色（`--ref-low`、`--ref-mid`）。
- 測試：`tests/js/lib.test.js` 新增時間加權 vs 筆數、14 天與 3 個價位的邊界、`suspect`／`value <= 0` 排除、
  現價高於歷史最高／低於歷史最低（0／100）、`windowDays`、空陣列與單點、45 天合成資料的標籤與百分比、
  資料累積中不出現便宜／貴字樣、顯示的百分比不跨越門檻、`fmtNT`／`fmtYMD`。

## [0.7.1] - 2026-12-12
### Changed
- `config/watchlist.yml`：範例規則改為註解，預設不設任何目標價通知（只看網站趨勢）。測試改為驗證註解範例取消註解後仍然有效。

## [0.7.0] - 2026-12-12
### Added
- PWA：網站可以「加到主畫面」並以獨立視窗開啟。
  - `site/manifest.webmanifest`（名稱「原價屋零件價格追蹤」／「零件價」，`start_url`、`scope` 都是 `./`，`display: standalone`，
    `lang: zh-TW`，顏色同 `style.css` 的 `--accent`／`--bg`），各頁 `<head>` 加 manifest、theme-color、apple-touch-icon 與 iOS 相關 meta。
  - 原創圖示（藍底白色下跌折線＋箭頭，無任何品牌標誌）：`scripts/make_icons.py`（Pillow，依賴寫在新的 `requirements-dev.txt`）
    產生 `site/icons/icon-192.png`、`icon-512.png`、`icon-512-maskable.png`（內容在 80% 安全區內，腳本會檢查）、
    `apple-touch-icon.png`（180×180、不透明）。
  - `site/sw.js` service worker（`common.js` 以相對路徑 `sw.js` 註冊，失敗不影響網站）：
    網頁本體（HTML／CSS／JS／圖示，以及 jsdelivr 的 uPlot）stale-while-revalidate；
    `data/*.json`、`data/**/*.csv` network-first，4 秒逾時或離線才用快取，成功就更新快取。
    快取名稱 `pcpt-v{VERSION}`，activate 時清掉舊版快取，`skipWaiting` + `clients.claim`。
  - 用快取資料時，畫面頂端顯示「目前離線，顯示的是 {時間} 的資料」（逾時、伺服器錯誤也有對應提示）。
  - 版本字串只來自 `VERSION`：`pages.yml` 組 `_site/` 時把 `sw.js` 的 `__PCPT_VERSION__` 換成版本號並檢查；改 `VERSION` 也會觸發部署。
  - 頁尾加安裝說明（Android Chrome／iPhone Safari）。
  - 快取策略抽成 `site/sw-lib.js` 純函式（路徑分類、逾時 fallback、版本清除）。
- ntfy 推播：`scraper/notify.py` 新增第三個通知管道。
  - secrets `NTFY_TOPIC`（必要，缺就略過）、`NTFY_SERVER`（選填，預設 `https://ntfy.sh`）；`scrape.yml` 的 notify 步驟帶入這兩個環境變數。
  - 對伺服器根網址做 JSON publish（標題、內容都在 JSON body，不用 header），主題名稱不會出現在網址或 log。
  - 同一次執行合併成一則：標題「N 項零件降價」，每行一項（品名最多 40 字＋現價＋目標價），最多 10 行，其餘「…還有 M 項」；
    點通知開 Pages 網址；任何一項比前次價格跌 ≥ 20% 時 priority 4，否則 3。
  - 失敗（網路錯誤、非 2xx）只記 warning，不讓工作失敗；24 小時去重與其他管道共用 `data/alert_state.json`。
  - `python -m scraper.notify --test-ntfy` 送一則測試通知（缺 `NTFY_TOPIC` 時印「請先設定 NTFY_TOPIC」並 exit 1）。
  - `.github/workflows/ntfy-test.yml`：只能手動觸發（`workflow_dispatch`）、`permissions: contents: read`，
    在手機上按「Actions → ntfy-test → Run workflow」就能送測試通知，不用在電腦命令列打主題名稱。
  - `docs/NOTIFY.md` 新增「3. 設定 ntfy」與主題名稱的安全提醒。
- 測試：`tests/js/sw.test.js`（路徑分類、cache key、版本清除、network-first 各種逾時／離線／錯誤、SWR、提示文字）、
  `tests/js/sw-worker.test.js`（在模擬的 service worker 環境實際跑 `sw.js` 的 install／activate／fetch）、
  `tests/test_pwa.py`（manifest 欄位與顏色、圖示存在與尺寸、apple-touch-icon 無透明、每頁 head 標籤與安裝說明、相對路徑、版本注入）、
  `tests/test_notify_ntfy.py`（mock HTTP：JSON 結構、合併、截斷、優先度、缺 secret 略過、HTTP 失敗不拋例外、共用去重、`--test-ntfy`）、
  `tests/test_workflows.py`（ntfy-test workflow 只有手動觸發、最小權限、帶入 secrets、執行 `--test-ntfy`）。

## [0.6.0] - 2026-12-11
### Added
- `python -m scraper.market`：行情指數（PLAN §3.4），寫到 `data/index/`。
  - A. 同款連鎖指數（每個分類）：上次與這次都在架的同一品項取 p_t/p_{t-1} 中位數連乘，各分類第一次出現 = 100；
    `suspect` 不計；同款 < 5 該期記為無資料、指數沿用前值。`chain.csv` 每次抓取每分類一行。
  - B. 單位化行情：DRAM（桌上型 DDR5／DDR4 每 GB 中位數、16G×2 套條中位數）、SSD（NVMe／SATA 每 GB 中位數、1TB／2TB 中位數）、
    HDD（每 TB 中位數）、GPU（晶片家族含記憶體容量，例 RTX 4060 Ti 8G，中位數）、CPU（同型號盒裝／散裝／MPK 取最低）。
    搭機價／組裝價／任搭價與 `suspect` 不計。`unit.csv` 只記變動，`series.json` 記序列名稱與單位。
  - 同一次抓取只算一次（`state.json`）；中途失敗重跑會覆蓋該期的列，不會重複。
- `scraper/specs.py`：容量（DRAM 總容量／單條／條數、SSD／HDD 容量與 1TB／2TB 級距）、DDR 世代、記憶體類型（桌上型／筆電／伺服器）、
  SSD 介面、GPU 晶片與記憶體、CPU 型號解析，各自獨立的函式。
- `site/market.html`：同款指數表與走勢圖、單位化行情（DRAM／SSD／HDD／GPU／CPU 分頁）表與走勢圖、限制說明。各頁導覽加上「行情」。
- `lib.js`：`PT.pointsOf()`、`PT.lastValue()`、`PT.changeOver()`、`PT.fmtUnit()`。
- `scrape.yml` 在資料更新後計算指數（`continue-on-error`），有變動也會 commit；`pages.yml` 不部署 `data/index/state.json`。
- 測試：規格解析用 fixture 真實品名（CPU／記憶體／SSD，並檢查 fixture 內每一筆都解析得到），GPU／HDD 用手寫的原價屋風格品名；
  連鎖指數（中位數、連乘、上下架不影響、suspect 排除、同款不足、新分類）、單位化行情、檔案寫入與 CLI。

## [0.5.0] - 2026-12-11
### Added
- `config/builds.yml`：整機配單，內建「我的 2025 主機」（Ryzen 5 9600X／ASUS B650M-AYW WIFI／Kingston FURY Beast DDR5-6000 16G×2／
  Kingston NV3 2TB／ASUS DUAL RTX 4060 Ti 8G／ASUS A31／SilverStone 1200W 白金／Thermalright Burst Assassin 120，購入總價 NT$38,467）。
  零件規則寫法同 watchlist（`id` 或 `match`，可加 `category`／`group`），另有 `qty`。
- `python -m scraper.builds`：每個零件取符合品項的最低價；找不到時標「原價屋已無此品項」，並以名稱相似度列出同分類最接近的 3 筆。
  輸出 `data/builds.json`（各零件現價、合計、是否完整、缺哪些零件 `missing`、與購入價差額與百分比），
  以及 `data/builds_history.csv`（`date,build,total,parts_found,parts_total,complete`，每台每天一筆，同一天以最後一次為準；
  舊資料沒有 `complete` 欄時依 `parts_found == parts_total` 補上）。
  - 有零件找不到時，合計只是「已找到零件」的加總，**不計算**與購入價的差額／百分比（`diff`、`pct` 為 `null`），
    以免缺件看起來像降價。
- `site/builds.html`：各零件現價（連到走勢頁）、合計、與當初差額／百分比、缺貨零件的替代建議、配單總價走勢圖。各頁導覽加上「配單」。
  - 缺件時改顯示「已找到 6/8 項，合計 $42,128（缺：顯示卡、電源，無法與當初比較）」，不顯示差額。
  - 走勢圖把缺件的日子畫成另一條虛線「缺件時（不可比）」，不會和完整報價連成一條線。
- `scrape.yml` 在資料更新後執行估價（`continue-on-error`），估價結果有變也會 commit。
- `lib.js`：`PT.parseTable()`、`PT.rowComplete()`、`PT.buildChartData()`、`PT.buildShortfall()`。
- 測試：設定檔驗證、預設配單規則對 fixture 真實品名的比對（CPU／記憶體／SSD）與其他零件的典型品名、缺貨替代清單、
  數量與最低價、缺件時不算差額、搭機價不列入、每日歷史覆寫與 `complete` 欄（含舊資料補欄）、前端缺件標題與走勢圖分線、CLI。

## [0.4.0] - 2026-12-11
### Added
- `config/watchlist.yml`：降價清單，每筆 `id` 或 `match`（正規式比對品名），可加 `category`／`group` 正規式限定範圍，
  `target` 目標價、`note` 備註；內建 DDR5 16G×2、RTX 5070 Ti、NVMe 2TB 三筆範例。
- `scraper/match.py`：品項選擇規則（NFKC、不分大小寫、取最低價），之後配單估價也會用。
  - `match` 規則預設排除「限搭／限搭機／搭機價／組裝價／限組裝／限整機／任搭」這類搭整機才有的價格，避免把它當成最低價；
    規則加 `include_bundle: true` 可改回納入。`id` 規則不受影響。
- `python -m scraper.notify`：讀 `data/latest.json`，每條規則取「現價 ≤ target 且不是 suspect」中最便宜的一筆通知；
  同品項 24 小時內不重複（`data/alert_state.json`，保留 7 天）。
  - GitHub Issue（預設）：每筆一個 Issue，label `price-alert`，標題含品名與價格，內文附走勢頁連結與同條件其他品項。
  - LINE Messaging API push（選用，`LINE_CHANNEL_ACCESS_TOKEN`／`LINE_USER_ID`）：同一次執行合併成一則訊息；HTTP 429 只記 warning。
  - 各管道獨立、失敗互不影響、缺 secrets 自動略過；至少一個管道送達才記錄狀態，全部失敗下次會重試。
- `scrape.yml` 在資料更新後執行通知（`continue-on-error`，通知出錯不會擋住資料 commit）；通知狀態有變也會 commit。
- `docs/NOTIFY.md`：LINE 官方帳號 + Messaging API 設定步驟（繁中）。
- 測試：規則比對、搭機價排除（用 fixture 真實品名）、watchlist 驗證、目標價邊界、suspect 排除、24h 去重、兩管道互不影響、LINE 429、LINE 合併成一則與長度上限、缺 secrets 略過、CLI。

### Changed
- `pages.yml` 部署時排除 `data/alert_state.json`。

## [0.3.0] - 2026-12-11
### Added
- `site/`：純 HTML/CSS/vanilla JS，無 build；手機優先、繁中介面、跟隨系統深色模式。
  - 首頁 `index.html`：搜尋框即時過濾（NFKC、不分大小寫、多個關鍵字都要符合）、分類下拉、排序（原價屋順序／價格／最近變動）；
    清單顯示品名、現價、前次價、漲跌箭頭（▲紅漲 ▼綠跌）、「下殺」與「待確認」（suspect）標記；每次顯示 100 筆，可「顯示更多」；
    搜尋條件寫進網址，可直接分享。
  - 品項頁 `item.html?id=`：讀該分類 CSV，用 uPlot（jsdelivr CDN，固定 1.6.32）畫階梯線並延伸到現在，標出歷史最低／最高；
    顯示現價、歷史最低／最高（含日期）、30 日漲跌（上架不滿 30 天改顯示「上架以來」）與價格變動紀錄表；已下架品項從 `items.json` 找回。
  - `lib.js`：不碰 DOM 的計算函式（CSV 解析、統計、搜尋、格式化），可在 Node 下測試。
- `.github/workflows/pages.yml`：把 `site/` 與 `data/` 組成 `_site/` 部署到 GitHub Pages（`actions/deploy-pages`；
  `permissions: pages: write, id-token: write, contents: read`）。觸發：main 上 `site/**` 變動、`scrape` 成功完成後（`workflow_run`）、手動。
- 測試：`tests/js/lib.test.js`（`node --test`，由 pytest 呼叫；沒有 node 時 skip）、`tests/test_site.py`（頁面引用的檔案存在、
  CDN 只用 jsdelivr 且固定版本、`lang`／viewport、沒有 ES module／build）。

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
