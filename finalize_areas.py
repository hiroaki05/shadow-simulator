import sys, os, json
sys.argv = ['x', '/tmp/pc/zz', '/tmp/pc/out', 'x']
import numpy as np, rasterio
from rasterio.transform import from_origin
AREAS = [("都心4区（千代田・中央・港・新宿）", "toshin", "/tmp/pc/toshin_list.json"), ("羽田空港周辺", "haneda", "/tmp/pc/haneda_list.json")]
RO = 8.0
out = []
for name, key, lst in AREAS:
    ok = []
    for m in json.load(open(lst)):
        f = f"/tmp/pc/out/t/{m}.tif"
        if not os.path.exists(f): continue
        with rasterio.open(f) as d: b = d.bounds
        ok.append((m, [b.left, b.bottom, b.right, b.top]))
    X0 = min(b[0] for _, b in ok); Y0 = min(b[1] for _, b in ok); X1 = max(b[2] for _, b in ok); Y1 = max(b[3] for _, b in ok)
    W, H = int(np.ceil((X1 - X0) / RO)), int(np.ceil((Y1 - Y0) / RO))
    ov = np.full((H, W), -9999, np.float32); f = int(RO / 0.5)
    for m, b in ok:
        with rasterio.open(f"/tmp/pc/out/t/{m}.tif") as d: a = d.read(1)
        h2, w2 = a.shape[0] // f, a.shape[1] // f
        a = a[:h2 * f, :w2 * f].reshape(h2, f, w2, f).max(axis=(1, 3))
        r0, c0 = int(round((Y1 - b[3]) / RO)), int(round((b[0] - X0) / RO))
        h2, w2 = min(h2, H - r0), min(w2, W - c0)
        ov[r0:r0 + h2, c0:c0 + w2] = np.maximum(ov[r0:r0 + h2, c0:c0 + w2], a[:h2, :w2])
    ov = np.round(ov * 10) / 10
    with rasterio.open(f"/tmp/pc/out/overview_{key}.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32", crs="EPSG:6677",
                       transform=from_origin(X0, Y1, RO, RO), nodata=-9999, compress="deflate", predictor=3, zlevel=9) as d:
        d.write(ov, 1)
    out.append({"name": name, "epsg": 6677, "overview": f"dsm/overview_{key}.tif", "extent": [X0, Y0, X1, Y1],
                "tiles": [{"f": f"dsm/t/{m}.tif", "b": b} for m, b in ok]})
    print(name, len(ok), W, H)
json.dump(out, open("/tmp/pc/out/index.json", "w"), ensure_ascii=False)
if os.path.exists("/tmp/pc/out/overview.tif"): os.remove("/tmp/pc/out/overview.tif")
