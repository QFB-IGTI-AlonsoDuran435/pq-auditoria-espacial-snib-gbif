import csv
import io
import json
import os
import zipfile
from collections import Counter

import numpy as np
import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import Point, shape
from shapely.strtree import STRtree

GBIF_ZIP = r"C:\Users\duran\Downloads\0016551-261214114630708.zip"
ECORT_SHP = r"C:\Users\duran\Downloads\capas_base\geo\ecort08cw.shp"
OUT_CSV = r"C:\Users\duran\Downloads\gbif_pq_en_ecort08gw_v1.csv"
OUT_JSON = r"C:\Users\duran\Downloads\cruce_ecort08gw_gbif_v1.json"

LON_BOUNDS = (-118.3660, -86.7107)
LAT_BOUNDS = (14.5340, 32.7174)
TARGET_GENERA = {"Pinus", "Quercus"}
COL_GRP_CANDIDATES = ("DESECON1", "DESECON", "NOM_ECO", "ECOREGION")


def parse_float(val):
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def resolver_columna_agrupacion(fields):
    for col in COL_GRP_CANDIDATES:
        if col in fields:
            return col
    raise KeyError(
        f"Ninguna columna esperada {COL_GRP_CANDIDATES} existe en {ECORT_SHP}. Disponibles: {fields}"
    )


def cargar_crs_shapefile(shp_path):
    prj_path = os.path.splitext(shp_path)[0] + ".prj"
    if os.path.exists(prj_path):
        with open(prj_path, "r", encoding="utf-8", errors="replace") as fh:
            wkt = fh.read().strip()
        if wkt:
            return CRS.from_wkt(wkt), "prj"
    return CRS.from_proj4(
        "+proj=lcc +lat_1=17.5 +lat_2=29.5 +lat_0=12 +lon_0=-102 "
        "+x_0=2500000 +y_0=0 +datum=WGS84 +units=m +no_defs"
    ), "fallback_lcc"


def cargar_ecoregiones(shp_path):
    if not os.path.exists(shp_path):
        raise FileNotFoundError(f"No se encontró el shapefile en: {shp_path}")

    crs_shp, crs_source = cargar_crs_shapefile(shp_path)
    transformer = Transformer.from_crs("EPSG:4326", crs_shp, always_xy=True)

    sf = shapefile.Reader(shp_path, encoding="cp850")
    fields = [f[0] for f in sf.fields[1:]]
    col_grp = resolver_columna_agrupacion(fields)
    idx_grp = fields.index(col_grp)

    geoms = []
    labels = []
    for sr in sf.iterShapeRecords():
        geom = shape(sr.shape.__geo_interface__)
        if not geom.is_valid:
            geom = geom.buffer(0)
        label = str(sr.record[idx_grp] or "").strip()
        geoms.append(geom)
        labels.append(label)

    tree = STRtree(geoms)
    geom_to_idx = {id(g): i for i, g in enumerate(geoms)}
    return geoms, labels, tree, geom_to_idx, col_grp, crs_shp, crs_source, transformer


def asignar_ecorregion(pt, geoms, labels, tree, geom_to_idx):
    candidatos = tree.query(pt, predicate="intersects")
    if len(candidatos) == 0:
        return None

    hits = []
    for cand in candidatos:
        if isinstance(cand, (int, np.integer)):
            idx = int(cand)
            g = geoms[idx]
        else:
            idx = geom_to_idx.get(id(cand))
            if idx is None:
                continue
            g = cand
        if g.intersects(pt):
            hits.append(labels[idx])

    if not hits:
        return None
    hits.sort()
    return hits[0]


def main():
    geoms, labels, tree, geom_to_idx, col_grp, crs_shp, crs_source, transformer = (
        cargar_ecoregiones(ECORT_SHP)
    )

    dentro_cnt = 0
    fuera_cnt = 0
    grupos_cnt = Counter()
    genero_dentro_cnt = Counter()
    genero_fuera_cnt = Counter()

    fieldnames_out = [
        "gbifID",
        "occurrenceID",
        "genus",
        "taxonRank",
        "basisOfRecord",
        "year",
        "datasetKey",
        "decimalLongitude",
        "decimalLatitude",
        "x_proj",
        "y_proj",
        "coordinateUncertaintyInMeters",
        "ecorregion_cruce",
        "dentro_ecort08gw",
    ]

    with zipfile.ZipFile(GBIF_ZIP) as zf_gbif, zf_gbif.open("occurrence.txt") as raw, open(
        OUT_CSV, "w", encoding="utf-8", newline=""
    ) as out_fh:
        text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
        reader = csv.DictReader(text, delimiter="\t")
        writer = csv.DictWriter(out_fh, fieldnames=fieldnames_out)
        writer.writeheader()

        for row in reader:
            genus = (row.get("genus") or "").strip()
            if genus not in TARGET_GENERA:
                continue

            lon = parse_float(row.get("decimalLongitude"))
            lat = parse_float(row.get("decimalLatitude"))
            if lon is None or lat is None:
                continue
            if not (LON_BOUNDS[0] <= lon <= LON_BOUNDS[1] and LAT_BOUNDS[0] <= lat <= LAT_BOUNDS[1]):
                continue

            x_proj, y_proj = transformer.transform(lon, lat)
            pt = Point(x_proj, y_proj)
            eco = asignar_ecorregion(pt, geoms, labels, tree, geom_to_idx)
            dentro = eco is not None

            if dentro:
                dentro_cnt += 1
                grupos_cnt[eco] += 1
                genero_dentro_cnt[genus] += 1
            else:
                fuera_cnt += 1
                genero_fuera_cnt[genus] += 1

            writer.writerow(
                {
                    "gbifID": row.get("gbifID", ""),
                    "occurrenceID": row.get("occurrenceID", ""),
                    "genus": genus,
                    "taxonRank": row.get("taxonRank", ""),
                    "basisOfRecord": row.get("basisOfRecord", ""),
                    "year": row.get("year", ""),
                    "datasetKey": row.get("datasetKey", ""),
                    "decimalLongitude": lon,
                    "decimalLatitude": lat,
                    "x_proj": x_proj,
                    "y_proj": y_proj,
                    "coordinateUncertaintyInMeters": row.get("coordinateUncertaintyInMeters", ""),
                    "ecorregion_cruce": eco or "",
                    "dentro_ecort08gw": int(dentro),
                }
            )

    total_pq_bbox = dentro_cnt + fuera_cnt
    resumen = {
        "version": "v1.3.0-shapely22-npint-pyproj-cp850-gbif-pq",
        "archivo_gbif": os.path.basename(GBIF_ZIP),
        "shapefile_usado": ECORT_SHP,
        "crs_origen_puntos": "EPSG:4326",
        "crs_shapefile_fuente": crs_source,
        "crs_shapefile_nombre": crs_shp.name,
        "n_poligonos_ecort08gw": len(geoms),
        "pq_bbox_filtrados": total_pq_bbox,
        "pq_dentro_ecort08gw": dentro_cnt,
        "pq_fuera_ecort08gw": fuera_cnt,
        "columna_agrupacion": col_grp,
        "top_grupos": dict(grupos_cnt.most_common()),
        "genero_dentro": dict(genero_dentro_cnt.most_common()),
        "genero_fuera": dict(genero_fuera_cnt.most_common()),
    }

    with open(OUT_JSON, "w", encoding="utf-8") as jf:
        json.dump(resumen, jf, indent=2, ensure_ascii=False)

    print(json.dumps(resumen, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
