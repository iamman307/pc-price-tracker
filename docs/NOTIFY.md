# 降價通知設定

降價通知由 `.github/workflows/scrape.yml` 在每次抓取後執行 `python -m scraper.notify`。

| 管道 | 需要設定 | 說明 |
|---|---|---|
| GitHub Issue | 不用（預設開啟） | 每筆降價開一個 Issue，label `price-alert`。GitHub 預設會寄 email 給 repo 擁有者（可在 GitHub 的 Settings → Notifications 調整）。 |
| LINE | `LINE_CHANNEL_ACCESS_TOKEN`、`LINE_USER_ID` 兩個 repo secrets | 用 LINE 官方帳號 + Messaging API 推播給自己。同一次執行的多筆降價合併成**一則**訊息。沒設 secrets 就自動略過。 |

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

## 額度

- 免費方案每月可發送的訊息則數有限（約 200 則，以官方帳號後台「方案」頁顯示為準）。這個專案一次執行最多推 1 則，一天 2 次、一個月最多約 60 則。
- 用完額度時 API 回 HTTP 429，workflow log 會出現 warning，但不會讓工作失敗，GitHub Issue 照常開。
- 查本月已用量：`curl -H "Authorization: Bearer $LINE_CHANNEL_ACCESS_TOKEN" https://api.line.me/v2/bot/message/quota/consumption`
