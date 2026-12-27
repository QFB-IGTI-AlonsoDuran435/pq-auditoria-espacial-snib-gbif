from pathlib import Path
import io
import struct
import zipfile
import numpy as np
import pandas as pd

downloads = Path(r"C:\Users\duran\Downloads")
shp_path = downloads / "capas_base" / "lambert" / "ecort08gw.shp"
bbox = struct.unpack("<4d", shp_path.read_bytes()[36:68])  # (xmin, ymin, xmax, ymax)

zips = [
    downloads / "SNIBEjemplares_20261225_001012.zip",
    downloads / "SNIBEjemplares_20261225_002033.zip",
    downloads / "SNIBEjemplares_20261225_061552.zip",
    downloads / "SNIBEjemplares_20261225_061825.zip",
]

USECOLS = [
    "idejemplar", "genero", "especie", "generovalido", "especievalida",
    "longitud", "latitud", "incertidumbreXY", "ecorregionterrestremapa", "aniocolecta",
]
PQ = {"pinus", "quercus"}
CHUNK = 250_000

def norm_series(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.lower()

filas = []
for zp in zips:
    if not zp.exists():
        continue
    with zipfile.ZipFile(zp, "r") as zf:
        datos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
        objetivo = max(datos, key=lambda x: x.file_size)

        n_raw = n_geo = n_bbox = 0
        n_pq_raw_gen = n_pq_val_gen = n_pq_union = n_pq_bbox = n_discrep_pq = 0
        ids_pq_bbox = set()

        with zf.open(objetivo.filename, "r") as raw_stream:
            text_stream = io.TextIOWrapper(raw_stream, encoding="utf-8-sig", errors="replace", newline="")
            reader = pd.read_csv(text_stream, usecols=USECOLS, chunksize=CHUNK, low_memory=False)
            for ch in reader:
                n_raw += len(ch)
                lon = pd.to_numeric(ch["longitud"], errors="coerce")
                lat = pd.to_numeric(ch["latitud"], errors="coerce")
                ok_xy = lon.notna() & lat.notna() & (lon.abs() <= 180) & (lat.abs() <= 90) & ~((lon == 0) & (lat == 0))
                n_geo += int(ok_xy.sum())

                in_bb = ok_xy & lon.between(bbox[0], bbox[2]) & lat.between(bbox[1], bbox[3])
                n_bbox += int(in_bb.sum())

                g_raw = norm_series(ch["genero"])
                g_val = norm_series(ch["generovalido"])
                m_raw = g_raw.isin(PQ)
                m_val = g_val.isin(PQ)
                m_uni = m_raw | m_val

                n_pq_raw_gen += int(m_raw.sum())
                n_pq_val_gen += int(m_val.sum())
                n_pq_union += int(m_uni.sum())
                n_pq_bbox += int((m_uni & in_bb).sum())

                e_raw = norm_series(ch["especie"])
                e_val = norm_series(ch["especievalida"])
                discrep = m_uni & ((g_raw != g_val) | (e_raw != e_val))
                n_discrep_pq += int(discrep.sum())

                if "idejemplar" in ch.columns:
                    ids_pq_bbox.update(ch.loc[m_uni & in_bb, "idejemplar"].dropna().astype(str).tolist())

        filas.append({
            "zip": zp.name,
            "n_raw": n_raw,
            "n_geo_ok": n_geo,
            "n_in_bbox": n_bbox,
            "pq_gen_orig": n_pq_raw_gen,
            "pq_gen_val": n_pq_val_gen,
            "pq_union": n_pq_union,
            "pq_in_bbox": n_pq_bbox,
            "pq_ids_unicos_bbox": len(ids_pq_bbox),
            "pq_discrep_tax": n_discrep_pq,
        })

out = pd.DataFrame(filas)
out_csv = downloads / "denominadores_snib_v1.csv"
out.to_csv(out_csv, index=False, encoding="utf-8-sig")
print(out.to_string(index=False))
print("\nGuardado en:", out_csv)
