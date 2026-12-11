# pc-price-tracker

原價屋零件價格追蹤：走勢、降價通知、配單估價、DRAM/SSD 行情指數。規格見 docs/PLAN.md。

## 開發

```sh
pip install -r requirements.txt
pytest
python -m scraper.fetch --dry-run              # 抓一次原價屋並印出摘要（不寫檔）
python -m scraper.fetch --from-file page.html  # 解析存下來的頁面（原始 Big5 bytes）
python -m scraper.update --from-file page.html --data-dir /tmp/data  # 用存下的頁面跑一次資料更新
python scripts/make_fixture.py page.html tests/fixtures/coolpc_trimmed.html  # 重建測試 fixture
```

## 資料更新

`.github/workflows/scrape.yml` 每天 UTC 02:17、10:17（台灣約 10:17、18:17）執行 `python -m scraper.update`，
有變動才 commit 到 `data/`。格式見 [`data/README.md`](data/README.md)。
