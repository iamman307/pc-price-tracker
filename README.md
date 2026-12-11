# pc-price-tracker

原價屋零件價格追蹤：走勢、降價通知、配單估價、DRAM/SSD 行情指數。規格見 docs/PLAN.md。

## 開發

```sh
pip install -r requirements.txt
pytest
python -m scraper.fetch --dry-run              # 抓一次原價屋並印出摘要（不寫檔）
python -m scraper.fetch --from-file page.html  # 解析存下來的頁面（原始 Big5 bytes）
python scripts/make_fixture.py page.html tests/fixtures/coolpc_trimmed.html  # 重建測試 fixture
```
