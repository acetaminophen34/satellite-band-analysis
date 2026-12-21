import json, os, sys, subprocess

sys.path.insert(0, "/tmp/pylibs")
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.transform import from_bounds

lid, lon, lat = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
bbox = [lon - 0.055, lat - 0.045, lon + 0.055, lat + 0.045]


def post(data):
    data = dict(data)
    data["fields"] = {
        "include": [
            "id",
            "properties.datetime",
            "properties.eo:cloud_cover",
            "assets.blue.href",
            "assets.green.href",
            "assets.red.href",
            "assets.nir.href",
            "assets.swir16.href",
            "assets.vv.href",
            "assets.vh.href",
            "geometry",
            "links",
        ]
    }
    out = subprocess.check_output(
        [
            "curl",
            "-s",
            "--retry",
            "3",
            "-X",
            "POST",
            "https://earth-search.aws.element84.com/v1/search",
            "-H",
            "Content-Type: application/json",
            "-d",
            json.dumps(data),
        ],
        timeout=120,
    )
    return json.loads(out)


def _in_ring(pt, ring):
    x, y = pt
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][:2]
        x2, y2 = ring[(i + 1) % n][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def covers(f):
    # scene geometry must contain all 4 bbox corners (tile-edge scenes rejected)
    g = f.get("geometry") or {}
    polys = []
    if g.get("type") == "Polygon":
        polys = [g["coordinates"]]
    elif g.get("type") == "MultiPolygon":
        polys = g["coordinates"]
    corners = [
        (bbox[0], bbox[1]),
        (bbox[0], bbox[3]),
        (bbox[2], bbox[1]),
        (bbox[2], bbox[3]),
    ]
    return any(all(_in_ring(c, poly[0]) for c in corners) for poly in polys)


def search(coll, dt):
    feats = []
    data = {"collections": [coll], "bbox": bbox, "datetime": dt, "limit": 50}
    for _ in range(10):
        d = post(data)
        feats += d["features"]
        nxt = [l for l in d.get("links", []) if l.get("rel") == "next"]
        if not nxt or not nxt[0].get("body"):
            break
        data = nxt[0]["body"]
    return feats


def best(dt):
    feats = [f for f in search("sentinel-2-l2a", dt) if covers(f)]
    if not feats:
        raise SystemExit("no covering S2 scene " + dt)
    return sorted(feats, key=lambda f: f["properties"].get("eo:cloud_cover", 100))[0]


s2_new = best("2026-11-01T00:00:00Z/2026-12-20T00:00:00Z")
s2_old = best("2026-07-01T00:00:00Z/2026-10-15T00:00:00Z")
s1 = [
    f
    for f in search("sentinel-1-grd", "2026-11-01T00:00:00Z/2026-12-20T00:00:00Z")
    if covers(f)
]
if len(s1) < 2:
    raise SystemExit("not enough covering S1 scenes")
s1_new = s1[0]
s1_old = s1[2] if len(s1) > 2 else s1[1]
W = H = 512
dst_transform = from_bounds(*transform_bounds("EPSG:4326", "EPSG:3857", *bbox), W, H)


def fetch(url):
    out = np.zeros((H, W), dtype=np.float32)
    with rasterio.open(url) as src:
        gcps, crs = src.gcps
        if gcps:
            reproject(
                source=rasterio.band(src, 1),
                destination=out,
                src_crs=crs,
                gcps=gcps,
                dst_transform=dst_transform,
                dst_crs="EPSG:3857",
                resampling=Resampling.bilinear,
                src_nodata=0,
                dst_nodata=0,
            )
        else:
            reproject(
                source=rasterio.band(src, 1),
                destination=out,
                dst_transform=dst_transform,
                dst_crs="EPSG:3857",
                resampling=Resampling.bilinear,
                src_nodata=0,
                dst_nodata=0,
            )
    return out


bands = {}
for label, feat in [("old", s2_old), ("new", s2_new)]:
    for k in ["blue", "green", "red", "nir", "swir16"]:
        bands[f"{k}_{label}"] = fetch(feat["assets"][k]["href"]) / 10000.0
for label, feat in [("old", s1_old), ("new", s1_new)]:
    for k in ["vv", "vh"]:
        a = fetch(feat["assets"][k]["href"])
        bands[f"{k}_{label}"] = np.where(
            a > 0, 20 * np.log10(np.maximum(a, 1)) - 83, -30
        )
order = [
    f"{k}_{t}"
    for t in ["old", "new"]
    for k in ["blue", "green", "red", "nir", "swir16", "vv", "vh"]
]
out = bytearray()
scales = {}
for k in order:
    lo, hi = (-48, -12) if k.startswith(("vv", "vh")) else (0, 0.45)
    out += np.clip((bands[k] - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8).tobytes()
    scales[k] = [lo, hi]
web = os.path.expanduser("~/workspace/band-playground/web")
open(f"{web}/data-{lid}.bin", "wb").write(out)
meta = {
    "bbox": bbox,
    "s2_old_date": s2_old["properties"]["datetime"][:10],
    "s2_new_date": s2_new["properties"]["datetime"][:10],
    "s1_old_date": s1_old["properties"]["datetime"][:10],
    "s1_new_date": s1_new["properties"]["datetime"][:10],
    "s2_cloud_old": round(s2_old["properties"]["eo:cloud_cover"], 1),
    "s2_cloud_new": round(s2_new["properties"]["eo:cloud_cover"], 1),
}
json.dump(
    {"order": order, "scales": scales, "meta": meta, "w": 512, "h": 512},
    open(f"{web}/meta-{lid}.json", "w"),
)
print(lid, meta)
