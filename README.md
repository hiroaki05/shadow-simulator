# 影シミュレーター

撮影地選びのために、指定した日時の太陽で建物・樹木の影を3D地図上に再現するウェブアプリです。

- 建物：Cesium ion の Japan 3D Buildings（PLATEAU）など
- 樹木込みの影：東京都デジタルツイン実現プロジェクト 区部点群データ（東京都）を加工したDSM（`dsm/`、千代田区・中央区・港区・新宿区、羽田空港周辺）
- `make_dsm.py`：点群（LAS/ZIP）から DSM GeoTIFF を作る
- `build_area.py`：図郭ZIP群から、図郭ごとのDSMタイルと概観、`dsm/index.json` を作る
