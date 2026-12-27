from pathlib import Path
import io
import json
import struct
import zipfile
import pandas as pd

downloads = Path(r"C:\Users\duran\Downloads")
shp_path = downloads / "capas_base" / "lambert" / "ecort08gw.shp"
bbox = struct.unpack("<4d", shp_path.read_bytes()[36:68])

zips = [
    downloads / "SNIBEjemplares_20261225_001012.zip",
    downloads / "SNIBEjemplares_20261225_002033.zip",
    downloads / "SNIBEjemplares_20261225_061552.zip",
    downloads / "SNIBEjemplares_20261225_061825.zip",
]

PQ = {"pinus", "quercus"}
CHUNK = 250_000

def norm_s(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.lower()

grupos_por_zip = {}
ids_pq_bbox = {}
ids_pq_all = {}

for zp in zips:
    if not zp.exists():
        continue
    with zipfile.ZipFile(zp, "r") as zf:
        datos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
        objetivo = max(datos, key=lambda x: x.file_size)

        conteo_gb = {}
        set_all = set()
        set_bbox = set()

        usecols = ["idejemplar", "grupobio", "genero", "generovalido", "longitud", "latitud"]
        with zf.open(objetivo.filename, "r") as raw_stream:
            text_stream = io.TextIOWrapper(raw_stream, encoding="utf-8-sig", errors="replace", newline="")
            for ch in pd.read_csv(text_stream, usecols=usecols, chunksize=CHUNK, low_memory=False):
                gb = ch["grupobio"].fillna("(vacío)").astype(str).str.strip().value_counts()
                for k, v in gb.items():
                    conteo_gb[k] = conteo_gb.get(k, 0) + int(v)

                m_pq = norm_s(ch["genero"]).isin(PQ) | norm_s(ch["generovalido"]).isin(PQ)
                if not m_pq.any():
                    continue

                sub = ch.loc[m_pq]
                ids_all = sub["idejemplar"].dropna().astype(str)
                set_all.update(ids_all.tolist())

                lon = pd.to_numeric(sub["longitud"], errors="coerce")
                lat = pd.to_numeric(sub["latitud"], errors="coerce")
                in_bb = lon.notna() & lat.notna() & lon.between(bbox[0], bbox[2]) & lat.between(bbox[1], bbox[3])
                ids_bb = sub.loc[in_bb, "idejemplar"].dropna().astype(str)
                set_bbox.update(ids_bb.tolist())

        top_gb = sorted(conteo_gb.items(), key=lambda x: x[1], reverse=True)[:8]
        grupos_por_zip[zp.name] = top_gb
        ids_pq_all[zp.name] = set_all
        ids_pq_bbox[zp.name] = set_bbox
        print(f"{zp.name}: PQ_all={len(set_all):,} | PQ_bbox={len(set_bbox):,} | top_grupobio={top_gb[:4]}")

k_big = "SNIBEjemplares_20261225_001012.zip"
k_sub = "SNIBEjemplares_20261225_061552.zip"

resumen = {
    "grupobio_top8": grupos_por_zip,
    "pq_all_traslape": {
        "001012": len(ids_pq_all.get(k_big, set())),
        "061552": len(ids_pq_all.get(k_sub, set())),
        "interseccion": len(ids_pq_all.get(k_big, set()) & ids_pq_all.get(k_sub, set())),
        "solo_061552": len(ids_pq_all.get(k_sub, set()) - ids_pq_all.get(k_big, set())),
        "union": len(ids_pq_all.get(k_big, set()) | ids_pq_all.get(k_sub, set())),
    },
    "pq_bbox_traslape": {
        "001012": len(ids_pq_bbox.get(k_big, set())),
        "061552": len(ids_pq_bbox.get(k_sub, set())),
        "interseccion": len(ids_pq_bbox.get(k_big, set()) & ids_pq_bbox.get(k_sub, set())),
        "solo_061552": len(ids_pq_bbox.get(k_sub, set()) - ids_pq_bbox.get(k_big, set())),
        "union": len(ids_pq_bbox.get(k_big, set()) | ids_pq_bbox.get(k_sub, set())),
    },
}

out_json = downloads / "corte_rapido_snib_v1.json"
out_json.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nTraslape PQ (bbox):", json.dumps(resumen["pq_bbox_traslape"], indent=2))
print("Guardado en:", out_json)
