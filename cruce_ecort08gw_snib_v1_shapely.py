from pathlib import Path
import io
import json
import zipfile
import numpy as np
import pandas as pd
import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

downloads = Path(r"C:\Users\duran\Downloads")
zip_path = downloads / "SNIBEjemplares_20261225_001012.zip"
shp_path = downloads / "capas_base" / "lambert" / "ecort08gw.shp"
prj_path = shp_path.with_suffix(".prj")

prj_txt = prj_path.read_text(encoding="utf-8", errors="replace").strip()
print("PRJ:", prj_txt)
crs_eco = CRS.from_user_input(prj_txt)
is_geo = crs_eco.is_geographic
transformer = None if is_geo else Transformer.from_crs("EPSG:4326", crs_eco, always_xy=True)

sf = shapefile.Reader(str(shp_path), encoding="cp850", encodingErrors="replace")
fields = [f[0] for f in sf.fields[1:] if f[0].upper() != "DELETIONFLAG"]
geoms, attrs = [], []
for sr in sf.iterShapeRecords():
    g = shape(sr.shape.__geo_interface__)
    if not g.is_valid:
        g = g.buffer(0)
    geoms.append(g)
    attrs.append(sr.record.as_dict())

tree = STRtree(geoms)
xmin, ymin, xmax, ymax = sf.bbox
print(f"Poligonos: {len(geoms)} | is_geo={is_geo} | Bounds: ({xmin:.4f}, {ymin:.4f}, {xmax:.4f}, {ymax:.4f})")

PQ = {"pinus", "quercus"}
CHUNK = 250_000
USECOLS = [
    "idejemplar", "genero", "especie", "generovalido", "especievalida",
    "longitud", "latitud", "incertidumbreXY", "ecorregionterrestremapa",
    "estadomapa", "aniocolecta",
]

def norm_s(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.lower()

partes = []
with zipfile.ZipFile(zip_path, "r") as zf:
    datos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
    objetivo = max(datos, key=lambda x: x.file_size)
    with zf.open(objetivo.filename, "r") as raw:
        txt = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        for i, ch in enumerate(pd.read_csv(txt, usecols=USECOLS, chunksize=CHUNK, low_memory=False), 1):
            m_pq = norm_s(ch["genero"]).isin(PQ) | norm_s(ch["generovalido"]).isin(PQ)
            if not m_pq.any():
                continue
            sub = ch.loc[m_pq].copy()
            lon = pd.to_numeric(sub["longitud"], errors="coerce")
            lat = pd.to_numeric(sub["latitud"], errors="coerce")
            ok = lon.notna() & lat.notna() & (lon.abs() <= 180) & (lat.abs() <= 90) & ~((lon == 0) & (lat == 0))
            if not ok.any():
                continue
            sub = sub.loc[ok].copy()
            lon_ok = lon.loc[ok].to_numpy()
            lat_ok = lat.loc[ok].to_numpy()
            if is_geo:
                xs, ys = lon_ok, lat_ok
            else:
                xs, ys = transformer.transform(lon_ok, lat_ok)
            sub["x_lam"] = xs
            sub["y_lam"] = ys
            in_bb = sub["x_lam"].between(xmin, xmax) & sub["y_lam"].between(ymin, ymax)
            if in_bb.any():
                partes.append(sub.loc[in_bb])
            if i % 40 == 0:
                print(f"  bloque {i} procesado...")

df_pq = pd.concat(partes, ignore_index=True).drop_duplicates(subset=["idejemplar"])
print(f"PQ unicos en bbox: {len(df_pq):,}")

col_grp = next((c for c in fields if any(k in c.upper() for k in ("DESECON", "ECORREG", "DESCRIP", "NOM"))), fields[0] if fields else None)
asign, n_dentro = [], 0
for idx_r, (x, y) in enumerate(zip(df_pq["x_lam"].to_numpy(), df_pq["y_lam"].to_numpy())):
    pt = Point(x, y)
    hits = tree.query(pt, predicate="intersects")
    if len(hits) > 0:
        hit_idx = int(hits[0])
        n_dentro += 1
        asign.append(attrs[hit_idx].get(col_grp) if col_grp else hit_idx)
    else:
        asign.append(None)
    if (idx_r + 1) % 100_000 == 0:
        print(f"  cruce: {idx_r+1:,}/{len(df_pq):,}")

df_pq["ecorregion_cruce"] = asign
resumen = {
    "version": "v1.0.1-shapely2-cp850",
    "crs_ecort08gw": crs_eco.to_string(),
    "is_geographic": is_geo,
    "n_poligonos_ecort08gw": len(geoms),
    "pq_bbox_unicos": int(len(df_pq)),
    "pq_dentro_ecort08gw": int(n_dentro),
    "pq_fuera_ecort08gw": int(len(df_pq) - n_dentro),
    "columna_agrupacion": col_grp,
    "top_grupos": pd.Series(asign).dropna().value_counts().head(15).to_dict(),
}
(downloads / "cruce_ecort08gw_snib_v1.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
df_pq.to_csv(downloads / "snib_pq_en_ecort08gw_v1.csv", index=False, encoding="utf-8-sig")
print(f"Dentro: {n_dentro:,} | Fuera: {len(df_pq)-n_dentro:,}")
