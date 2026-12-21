# 衛星バンド解析

Sentinel-2（光学）とSentinel-1（SAR）の各バンドを組み合わせて、NDVI・NDWI・偏波比などの指数や差分をノードで組んで体感できるWebツール。

公開ページ: https://acetaminophen34.github.io/satellite-band-analysis/

- 10地点 × 2時期の実データ（512×512）
- プリセット（解説付き）／ノードエディタ／生データ表示／スペクトル曲線
- SARは相対dB（未校正・地形補正なし）

## 構成

- `index.html` — 本体（単一ファイル）
- `data/` — 地点ごとのバンドデータ（`.bin`）とメタ情報（`meta*.json`）
- `src/fetch_loc.py` — Earth Search (STAC) からデータを取得するスクリプト

データ出典: Contains modified Copernicus Sentinel data 2026, processed by ESA / Element84 Earth Search.
