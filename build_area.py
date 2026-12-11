"""図郭ZIP群から、図郭ごとの0.5m DSMと、全体の2m概観DSM、index.json を作る"""
import sys, os, zipfile, json, glob, numpy as np, laspy, rasterio
from rasterio.transform import from_origin
from multiprocessing import Pool
ZIPDIR, OUT, NAME = sys.argv[1], sys.argv[2], sys.argv[3]
R, RO = 0.5, 4.0
os.makedirs(f"{OUT}/t", exist_ok=True)

def grid_sheet(zp):
    mesh = os.path.basename(zp)[:-4]
    try:
        return _grid(zp, mesh)
    except Exception as e:
        return mesh, None, repr(e)

def _grid(zp, mesh):
    if os.path.exists(f"{OUT}/t/{mesh}.tif"):
        with rasterio.open(f"{OUT}/t/{mesh}.tif") as d:
            b = d.bounds
        return mesh, [b.left, b.bottom, b.right, b.top], None
    try:
        with zipfile.ZipFile(zp) as z:
            n = [x for x in z.namelist() if x.lower().endswith(".las")][0]
            las = laspy.read(z.open(n))
    except Exception as e:
        return mesh, None, str(e)
    if len(las.points) == 0:
        return mesh, None, "点なし"
    X, Y = np.asarray(las.x), np.asarray(las.y)
    x0 = np.floor(X.min() / 100) * 100; y1 = np.ceil(Y.max() / 100) * 100
    x1 = np.ceil(X.max() / 100) * 100; y0 = np.floor(Y.min() / 100) * 100
    if x1 <= x0 or y1 <= y0:
        return mesh, None, "範囲が不正"

    W, H = int(round((x1 - x0) / R)), int(round((y1 - y0) / R))
    x, y, zz = np.asarray(las.x), np.asarray(las.y), np.asarray(las.z, dtype=np.float32)
    keep = np.isin(np.asarray(las.classification), [1, 2, 3])
    x, y, zz = x[keep], y[keep], zz[keep]
    c = np.clip(((x - x0) / R).astype(np.int64), 0, W - 1); r = np.clip(((y1 - y) / R).astype(np.int64), 0, H - 1)
    g = np.full(H * W, -np.inf, np.float32); np.maximum.at(g, r * W + c, zz); g = g.reshape(H, W)
    for _ in range(6):
        hole = ~np.isfinite(g)
        if not hole.any(): break
        p = np.pad(g, 1, constant_values=-np.inf)
        nb = np.max(np.stack([p[i:i + H, j:j + W] for i in range(3) for j in range(3)]), axis=0); g[hole] = nb[hole]
    g[~np.isfinite(g)] = -9999
    g = np.round(g * 20) / 20  # 5cm単位に丸めて圧縮を効かせる
    with rasterio.open(f"{OUT}/t/{mesh}.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32",
                       crs="EPSG:6677", transform=from_origin(x0, y1, R, R), nodata=-9999, compress="deflate",
                       predictor=3, zlevel=9) as d:
        d.write(g, 1)
    return mesh, [float(x0), float(y0), float(x1), float(y1)], None

if __name__ == "__main__":
    zips = sorted(glob.glob(f"{ZIPDIR}/*.zip"))
    with Pool(4) as p:
        res = p.map(grid_sheet, zips)
    ok = [(m, b) for m, b, e in res if b]
    for m, b, e in res:
        if e: print("失敗", m, e)
    X0 = min(b[0] for _, b in ok); Y0 = min(b[1] for _, b in ok); X1 = max(b[2] for _, b in ok); Y1 = max(b[3] for _, b in ok)
    W, H = int((X1 - X0) / RO), int((Y1 - Y0) / RO)
    ov = np.full((H, W), -9999, np.float32); f = int(RO / R)
    for m, b in ok:
        with rasterio.open(f"{OUT}/t/{m}.tif") as d: a = d.read(1)
        h2, w2 = a.shape[0] // f, a.shape[1] // f
        a = a[:h2 * f, :w2 * f].reshape(h2, f, w2, f).max(axis=(1, 3))
        r0, c0 = int((Y1 - b[3]) / RO), int((b[0] - X0) / RO)
        ov[r0:r0 + h2, c0:c0 + w2] = np.maximum(ov[r0:r0 + h2, c0:c0 + w2], a)
    ov = np.round(ov * 10) / 10
    with rasterio.open(f"{OUT}/overview.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32", crs="EPSG:6677",
                       transform=from_origin(X0, Y1, RO, RO), nodata=-9999, compress="deflate", predictor=3, zlevel=9) as d:
        d.write(ov, 1)
    json.dump([{"name": NAME, "epsg": 6677, "overview": "dsm/overview.tif",
                "tiles": [{"f": f"dsm/t/{m}.tif", "b": b} for m, b in ok]}], open(f"{OUT}/index.json", "w"), ensure_ascii=False)
    print(len(ok), "図郭", W, "x", H)
