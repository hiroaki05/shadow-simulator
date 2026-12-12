import sys, os, json, glob, subprocess, numpy as np, rasterio
from rasterio.transform import from_origin
from multiprocessing import Pool
sys.argv = ['x', '/tmp/pc/zz', '/tmp/pc/out', 'x']
import build_area as B

def work(item):
    mesh, url = item
    p = f"/tmp/pc/zz/{mesh}.zip"
    for _ in range(3):
        r = subprocess.run(["curl", "-s", "-m", "900", "-o", p, url])
        if r.returncode == 0 and os.path.getsize(p) > 0: break
    res = B.grid_sheet(p)
    try: os.remove(p)
    except OSError: pass
    return res

def finalize(name, RO=8.0):
    ok = []
    for f in sorted(glob.glob("/tmp/pc/out/t/*.tif")):
        with rasterio.open(f) as d: b = d.bounds
        ok.append((os.path.basename(f)[:-4], [b.left, b.bottom, b.right, b.top]))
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
    with rasterio.open("/tmp/pc/out/overview.tif", "w", driver="GTiff", width=W, height=H, count=1, dtype="float32", crs="EPSG:6677",
                       transform=from_origin(X0, Y1, RO, RO), nodata=-9999, compress="deflate", predictor=3, zlevel=9) as d:
        d.write(ov, 1)
    json.dump([{"name": name, "epsg": 6677, "overview": "dsm/overview.tif",
                "tiles": [{"f": f"dsm/t/{m}.tif", "b": b} for m, b in ok]}], open("/tmp/pc/out/index.json", "w"), ensure_ascii=False)
    print(len(ok), "図郭", W, "x", H)

if __name__ == "__main__":
    if sys.argv[-1] != 'finalize' and len(sys.argv) > 0:
        pass
    items = list(json.load(open("/tmp/pc/new_sheets.json")).items())
    with Pool(8) as p:
        for i, (m, b, e) in enumerate(p.imap_unordered(work, items)):
            if e: print("失敗", m, e, flush=True)
            if i % 50 == 0: print(i, "件", flush=True)
    finalize("千代田・中央・港・新宿")
