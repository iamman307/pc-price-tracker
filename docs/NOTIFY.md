# 降價通知設定

降價通知由 `.github/workflows/scrape.yml` 在每次抓取後執行 `python -m scraper.notify`。

| 管道 | 需要設定 | 說明 |
|---|---|---|
| GitHub Issue | 不用（預設開啟） | 每筆降價開一個 Issue，label `price-alert`。GitHub 預設會寄 email 給 repo 擁有者（可在 GitHub 的 Settings → Notifications 調整）。 |
| LINE | `LINE_CHANNEL_ACCESS_TOKEN`、`LINE_USER_ID` 兩個 repo secrets | 用 LINE 官方帳號 + Messaging API 推播給自己。同一次執行的多筆降價合併成**一則**訊息。沒設 secrets 就自動略過。 |
| ntfy | `NTFY_TOPIC`（必要）、`NTFY_SERVER`（選填） | 手機裝 ntfy App 訂閱自己的主題就能收到推播，免費、不用註冊。同一次執行的多筆降價合併成**一則**。沒設 `NTFY_TOPIC` 就自動略過。見下方「3. 設定 ntfy」。 |

三個管道共用 `data/alert_state.json`：同一品項 24 小時內只通知一次，任何一個管道送成功就算通知過。某個管道失敗只會在 log 留 warning，不會讓工作失敗。

> LINE Notify 已在 2025 年 3 月 31 日停止服務，所以這裡改用 Messaging API 的 push message。

## 1. 編輯降價清單

改 `config/watchlist.yml`（檔案開頭有欄位說明）。最常用的寫法：

```yaml
- note: DDR5 16G×2 套條
  category: '記憶體'
  match: 'DDR5.*16GB?\s*[*x×]\s*2|16GB?\s*[*x×]\s*2.*DDR5'
  target: 13000
```

- 原價屋品名有「限搭、搭機價、組裝價、限組裝、限整機、任搭主機板」的價格要搭整機或搭其他零件才買得到，`match` 規則預設**不算**，
  免得被這種價格誤觸通知。真的想算進來就在那條規則加 `include_bundle: true`。
- `category`、`group` 是部分比對：`category: '電源'` 會同時抓到「電源供應器」和「CASE 機殼(+電源)」，只要電供請寫 `'電源供應器'`。
- 想盯「某一個特定商品」：到網站品項頁，複製網址裡 `item.html?id=` 後面的 id，寫成 `id: xxxxxxxxxx`。
- 同一品項 24 小時內不會重複通知；單次變動超過 60%（被標成 `suspect`）的那一次不通知，下一次仍低於目標價才通知。

## 2. 設定 LINE（選用）

### 2-1 建立 LINE 官方帳號
1. 用自己的 LINE 帳號登入 [LINE Official Account Manager](https://manager.line.biz/)，建立一個 LINE 官方帳號（名稱隨意，例如「零件降價通知」）。
2. 方案選免費的那個就好。

### 2-2 啟用 Messaging API
1. 在 LINE Official Account Manager 進入剛建立的帳號 →「設定」→ 左側「Messaging API」→「啟用 Messaging API」。
2. 選擇或建立一個 Provider（名稱隨意），同意條款後完成。
3. （建議）「回應設定」裡把「自動回應訊息」關掉，免得你傳訊息給它時收到罐頭回覆。

### 2-3 發行 channel access token
1. 登入 [LINE Developers Console](https://developers.line.biz/console/)，點進剛才的 Provider → 對應的 channel。
2. 「Messaging API」分頁拉到最下面的 **Channel access token (long-lived)** → 按「Issue」。
3. 複製這串 token（這就是 `LINE_CHANNEL_ACCESS_TOKEN`）。**不要貼到任何檔案或 commit 裡。**

### 2-4 取得自己的 userId
1. 同一個 channel 的「Basic settings」分頁拉到最下面，**Your user ID** 那一串（`U` 開頭、共 33 個字元）就是 `LINE_USER_ID`。

### 2-5 加官方帳號好友
1. 「Messaging API」分頁上方有 QR code，用手機 LINE 掃描加好友。
2. 一定要是好友、而且沒有封鎖，push 訊息才收得到。

### 2-6 加到 GitHub repo secrets
1. GitHub repo →「Settings」→「Secrets and variables」→「Actions」→「New repository secret」。
2. 新增兩個 secret：
   - Name `LINE_CHANNEL_ACCESS_TOKEN`，Value 貼 2-3 的 token
   - Name `LINE_USER_ID`，Value 貼 2-4 的 userId

### 2-7 測試
- 「Actions」→「scrape」→「Run workflow」手動跑一次。有符合條件的品項時會收到 LINE；沒有的話可以暫時把某條規則的 `target` 調高來測，測完記得改回來。
- 也可以在自己電腦直接測 token 是否正確（會送出 1 則、計入額度）：

```sh
curl -X POST https://api.line.me/v2/bot/message/push \
  -H "Authorization: Bearer $LINE_CHANNEL_ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d "{\"to\":\"$LINE_USER_ID\",\"messages\":[{\"type\":\"text\",\"text\":\"測試\"}]}"
```

## 3. 設定 ntfy（選用）

[ntfy](https://ntfy.sh/) 是開源的推播服務：手機 App 訂閱一個「主題（topic）」，任何人往這個主題發訊息，App 就會跳通知。

> ⚠️ **安全提醒：ntfy.sh 的公開主題名稱就等於密碼。**
> 任何知道主題名稱的人都能訂閱（看到你的通知）也能發送（假冒通知給你）。
> - 請用**至少 20 字元的隨機名稱**，在自己電腦產生：
>   ```sh
>   python -c "import secrets;print('pcpt-'+secrets.token_urlsafe(16))"
>   ```
> - 主題名稱**不要**放進 repo、Issue、PR、commit 訊息或截圖，只放在 GitHub Secrets 和手機 App 裡。
> - 程式送出的通知內容只有零件名稱、價格與目標價，不含任何個資；主題名稱放在 JSON 內容裡送出，不會出現在網址或 log。
> - 如果不小心外流，換一個新名稱：App 取消訂閱舊的、訂閱新的，再更新 `NTFY_TOPIC` secret。

### 3-1 產生主題名稱
用上面的指令產生一串，例如 `pcpt-` 開頭、後面一串亂碼。先存在密碼管理器或記事本，等一下兩個地方要用。

### 3-2 手機安裝 ntfy App 並訂閱
1. 安裝 App：
   - Android：Google Play 搜尋「ntfy」（開發者 Philipp C. Heckel），或從 F-Droid 安裝。
   - iPhone：App Store 搜尋「ntfy」。
2. 打開 App → 右下角「+」（iPhone 是右上角「+」）→ **Topic name** 貼上 3-1 的名稱。
3. 伺服器保持預設 `ntfy.sh`（有自架伺服器才勾「Use another server」填自己的網址）→「Subscribe」。
4. 第一次開啟時允許通知權限。Android 建議到系統設定把 ntfy 的「電池最佳化」關掉，通知才不會延遲。

### 3-3 加到 GitHub repo secrets
1. GitHub repo →「Settings」→「Secrets and variables」→「Actions」→「New repository secret」。
2. Name `NTFY_TOPIC`，Value 貼 3-1 的主題名稱。
3. （選填）自架 ntfy 伺服器才需要再加 `NTFY_SERVER`，例如 `https://ntfy.example.com`；不設就用 `https://ntfy.sh`。
   iPhone 搭配自架伺服器時，伺服器要設定 `upstream-base-url` 才收得到即時通知（ntfy 官方文件有說明）；用 ntfy.sh 不需要。

### 3-4 測試（手機上就能做）
1. GitHub repo →「Actions」→ 左側「ntfy-test」→「Run workflow」→ 再按綠色「Run workflow」。
   用 GitHub App 或手機瀏覽器開 github.com 都可以按。
2. 幾秒後手機收到「零件價格追蹤：測試通知」就代表設定正確，點通知會打開網站。
3. 如果 job 失敗、log 出現「請先設定 NTFY_TOPIC」，代表 3-3 的 secret 還沒加或名稱打錯（要完全是 `NTFY_TOPIC`）。
   其他失敗（例如 HTTP 錯誤）請確認 `NTFY_SERVER` 沒有設錯；用 ntfy.sh 的話不要設它。

之後想看實際的降價通知，可以「Actions」→「scrape」→「Run workflow」手動跑一次。有符合條件的品項時會收到「N 項零件降價」；
沒有的話可以暫時把某條規則的 `target` 調高來測，測完記得改回來。

> 備註：在自己電腦也能測（主題名稱只放在這一次的環境變數，不要寫進檔案）：
> `NTFY_TOPIC='你的主題名稱' python -m scraper.notify --test-ntfy`。沒設 `NTFY_TOPIC` 時會印出提示並 exit 1。

### 通知長相
- 標題：「N 項零件降價」；內容每行一項：品名（超過 40 字會截短）＋現價＋目標價，最多 10 行，其餘寫「…還有 M 項」。
- 點通知會打開網站（GitHub Pages）。
- 有任何一項比前次價格跌 20% 以上時用較高的優先度（4），手機會比較明顯地提醒；其他時候是一般優先度（3）。

## 額度

- 免費方案每月可發送的訊息則數有限（約 200 則，以官方帳號後台「方案」頁顯示為準）。這個專案一次執行最多推 1 則，一天 2 次、一個月最多約 60 則。
- 用完額度時 API 回 HTTP 429，workflow log 會出現 warning，但不會讓工作失敗，GitHub Issue 照常開。
- 查本月已用量：`curl -H "Authorization: Bearer $LINE_CHANNEL_ACCESS_TOKEN" https://api.line.me/v2/bot/message/quota/consumption`
