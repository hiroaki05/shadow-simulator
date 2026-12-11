#!/usr/bin/env python3
"""東京都デジタルツインの点群（LAS / LAZ / ZIP）から、影シミュレーター用の DSM GeoTIFF を作る。

使い方:
    pip install laspy[lazrs] numpy rasterio
    python make_dsm.py 09LD1853.zip 09LD1854.zip ... -o dsm.tif
    python make_dsm.py ./las_folder -o dsm.tif --res 0.5

- 各セルの「一番高い点」を高さにするので、建物・樹木・高架などがすべて入る（DSM）。
- 東京都の点群は平面直角座標系 第IX系（EPSG:6677）なので既定は 6677。他の地域は --epsg で指定。
- 高さは点群の値（東京都は標高＝T.P.）のまま。ジオイド高の補正はアプリ側で行う。
- 点が無いセル（水面など）は周囲の値で埋める。
"""
import argparse, io, os, sys, zipfile, tempfile
import numpy as np

try:
    import laspy
    import rasterio
    from rasterio.transform import from_origin
except ImportError:
    sys.exit("必要なライブラリがありません:  pip install laspy[lazrs] numpy rasterio")

NOISE = {7, 18}  # LAS 分類のノイズ


def iter_las(paths):
    for p in paths:
        if os.path.isdir(p):
            for root, _, files in os.walk(p):
                for f in sorted(files):
                    if f.lower().endswith((".las", ".laz", ".zip")):
                        yield from iter_las([os.path.join(root, f)])
        elif p.lower().endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.lower().endswith((".las", ".laz")):
                        with tempfile.TemporaryDirectory() as td:
                            z.extract(n, td)
                            yield n, os.path.join(td, n)
        elif p.lower().endswith((".las", ".laz")):
            yield p, p


def read_points(path, chunk=5_000_000):
    with laspy.open(path) as f:
        for pts in f.chunk_iterator(chunk):
            x, y, z = np.asarray(pts.x), np.asarray(pts.y), np.asarray(pts.z)
            try:
                cls = np.asarray(pts.classification)
                keep = ~np.isin(cls, list(NOISE))
                x, y, z = x[keep], y[keep], z[keep]
            except Exception:
                pass
            yield x, y, z


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="LAS/LAZ/ZIP ファイル、またはそれが入ったフォルダ")
    ap.add_argument("-o", "--out", default="dsm.tif")
    ap.add_argument("--res", type=float, default=0.5, help="セルの大きさ（m）。既定 0.5")
    ap.add_argument("--epsg", type=int, default=6677, help="点群の座標系。既定 6677（第IX系）")
    ap.add_argument("--fill", type=int, default=6, help="穴埋めの繰り返し回数")
    a = ap.parse_args()

    if next(iter_las(a.inputs), None) is None:
        sys.exit("LAS/LAZ が見つかりませんでした")

    # 1回目: 範囲を調べる
    xmin = ymin = np.inf; xmax = ymax = -np.inf
    for name, path in iter_las(a.inputs):
        with laspy.open(path) as f:
            h = f.header
            xmin, ymin = min(xmin, h.mins[0]), min(ymin, h.mins[1])
            xmax, ymax = max(xmax, h.maxs[0]), max(ymax, h.maxs[1])
    r = a.res
    x0, y1 = np.floor(xmin / r) * r, np.ceil(ymax / r) * r
    W, H = int(np.ceil((xmax - x0) / r)) + 1, int(np.ceil((y1 - ymin) / r)) + 1
    print(f"範囲 {xmax-xmin:.0f} m × {ymax-ymin:.0f} m、{W}×{H} セル（{W*H*4/1e6:.0f} MB）")
    if W * H > 150_000_000:
        sys.exit("範囲が広すぎます。図郭を減らすか --res を大きくしてください")

    grid = np.full(H * W, -np.inf, dtype=np.float32)
    n = 0
    for name, path in iter_las(a.inputs):
        print("読み込み:", os.path.basename(name))
        for x, y, z in read_points(path):
            c = ((x - x0) / r).astype(np.int64)
            rr = ((y1 - y) / r).astype(np.int64)
            ok = (c >= 0) & (c < W) & (rr >= 0) & (rr < H)
            np.maximum.at(grid, rr[ok] * W + c[ok], z[ok].astype(np.float32))
            n += int(ok.sum())
    grid = grid.reshape(H, W)
    print(f"{n:,} 点を集計")

    # 穴埋め: 空セルを周囲8近傍の最大値で埋める
    for _ in range(a.fill):
        hole = ~np.isfinite(grid)
        if not hole.any():
            break
        p = np.pad(grid, 1, constant_values=-np.inf)
        nb = np.max(np.stack([p[i:i + H, j:j + W] for i in range(3) for j in range(3)]), axis=0)
        grid[hole] = nb[hole]
    nod = -9999.0
    grid[~np.isfinite(grid)] = nod

    with rasterio.open(a.out, "w", driver="GTiff", width=W, height=H, count=1, dtype="float32",
                       crs=f"EPSG:{a.epsg}", transform=from_origin(x0, y1, r, r), nodata=nod,
                       compress="deflate", predictor=3, tiled=True) as dst:
        dst.write(grid, 1)
    v = grid[grid != nod]
    print(f"書き出し: {a.out}（高さ {v.min():.1f}〜{v.max():.1f} m）")


if __name__ == "__main__":
    main()
