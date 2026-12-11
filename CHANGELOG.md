# Changelog

格式參考 [Keep a Changelog](https://keepachangelog.com/zh-TW/1.1.0/)，版本採 [SemVer](https://semver.org/lang/zh-TW/)。

## [0.1.0] - 2026-12-11
### Added
- 專案骨架：`VERSION`、`CHANGELOG.md`、`requirements.txt`、`pytest.ini`。
- `scraper/sources/coolpc.py`：原價屋 evaluate.php 解析器（cp950 解碼、分類／OPTGROUP 群組／價格／`↗`/`↘` 前價／旗標 `◆`、`★`、`熱賣`、`下殺到 <時間>`、`酷幣N`、`任搭N`；排除 disabled 註記列與「共有商品」摘要列）。
- 品項 id = 正規化名稱（NFKC＋空白合併）的 sha1 前 10 碼；同分類同名同價的重複列合併，其他重名以「名稱|分類|群組」區分。
- `python -m scraper.fetch --dry-run`（單一 request）與 `--from-file PATH`，印出分類數、品項數與 10 筆範例。
- `scripts/make_fixture.py` 與裁切過的 Big5 測試 fixture（4 個分類），以及 pytest 單元測試。
