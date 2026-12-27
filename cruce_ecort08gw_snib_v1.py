from pathlib import Path
import io
import json
import zipfile
import pandas as pd
import geopandas as gpd

downloads = Path(r"C:\Users\duran\Downloads")
zip_path = downloads / "SNIBEjemplares_20261225_001012.zip"
shp_path = downloads / "capas_base" / "lambert" / "ecort08gw.shp"

PQ = {"pinus", "quercus"}
CHUNK = 250_000

print("Cargando ecort08gw.shp...")
eco = gpd.read_file(shp_path)
if eco.crs is None:
    raise RuntimeError("ecort08gw.shp no tiene CRS definido (.prj faltante o vacío).")

# Detectar columnas descriptivas de la ecorregión si existen
cols_eco = [c for c in eco.columns if c.lower() != "geometry"]
print(f"Polígonos: {len(eco)} | CRS: {eco.crs} | Columnas: {cols_eco}")

eco_ll = eco.to_crs("EPSG:4326") if str(eco.crs).upper() != "EPSG:4326" else eco.copy()
minx, miny, maxx, maxy = eco_ll.total_bounds

def norm_s(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.lower()

# Columnas mínimas para el cruce y auditoría posterior
USECOLS = [
    "idejemplar", "genero", "especie", "generovalido", "especievalida",
    "longitud", "latitud", "incertidumbreXY", "ecorregionterrestremapa",
    "estadomapa", "aniocolecta",
]

print("Extrayendo subconjunto PQ en streaming desde 001012.zip...")
partes = []
with zipfile.ZipFile(zip_path, "r") as zf:
    datos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
    objetivo = max(datos, key=lambda x: x.file_size)
    with zf.open(objetivo.filename, "r") as raw_stream:
        text_stream = io.TextIOWrapper(raw_stream, encoding="utf-8-sig", errors="replace", newline="")
        for ch in pd.read_csv(text_stream, usecols=USECOLS, chunksize=CHUNK, low_memory=False):
            m_pq = norm_s(ch["genero"]).isin(PQ) | norm_s(ch["generovalido"]).isin(PQ)
            if not m_pq.any():
                continue
            sub = ch.loc[m_pq].copy()
            lon = pd.to_numeric(sub["longitud"], errors="coerce")
            lat = pd.to_numeric(sub["latitud"], errors="coerce")
            in_bb = lon.notna() & lat.notna() & lon.between(minx, maxx) & lat.between(miny, maxy)
            if in_bb.any():
                sub = sub.loc[in_bb].copy()
                sub["lon_num"] = lon.loc[in_bb].values
                sub["lat_num"] = lat.loc[in_bb].values
                partes.append(sub)

df_pq = pd.concat(partes, ignore_index=True).drop_duplicates(subset=["idejemplar"])
print(f"Registros PQ únicos en bbox listos para sjoin: {len(df_pq):,}")

gdf_pts = gpd.GeoDataFrame(
    df_pq,
    geometry=gpd.points_from_xy(df_pq["lon_num"], df_pq["lat_num"]),
    crs="EPSG:4326",
)

print("Ejecutando spatial join (within/intersects) contra ecort08gw...")
joined = gpd.sjoin(gdf_pts, eco_ll[cols_eco + ["geometry"]], how="left", predicate="intersects")

# Si un punto cae exactamente en un borde compartido, nos quedamos con la primera coincidencia para no duplicar idejemplar
joined_u = joined.drop_duplicates(subset=["idejemplar"]).copy()
n_total = len(joined_u)
n_dentro = int(joined_u["index_right"].notna().sum())
n_fuera = n_total - n_dentro

print(f"Total PQ bbox: {n_total:,} | Dentro de polígonos ecort08gw: {n_dentro:,} | Fuera: {n_fuera:,}")

# Guardar resumen por la columna de ecorregión más informativa (si existe DESECON1 / DESECON2 / etc.)
col_grp = next((c for c in cols_eco if "DESECON1" in c.upper() or "ECORREG" in c.upper() or "DESCRIP" in c.upper()), cols_eco[0] if cols_eco else None)
resumen_grp = {}
if col_grp:
    vc = joined_u.loc[joined_u["index_right"].notna(), col_grp].fillna("(sin etiqueta)").astype(str).value_counts()
    resumen_grp = {k: int(v) for k, v in vc.items()}
    print(f"\nTop conteo por '{col_grp}':")
    for k, v in list(resumen_grp.items())[:10]:
        print(f"  {k}: {v:,}")

out_res = {
    "version": "v1.0.0",
    "n_poligonos_ecort08gw": len(eco),
    "crs_original_ecort08gw": str(eco.crs),
    "pq_bbox_unicos": n_total,
    "pq_dentro_ecort08gw": n_dentro,
    "pq_fuera_ecort08gw": n_fuera,
    "columna_agrupacion": col_grp,
    "conteo_por_grupo": resumen_grp,
}

out_json = downloads / "cruce_ecort08gw_snib_v1.json"
out_json.write_text(json.dumps(out_res, ensure_ascii=False, indent=2), encoding="utf-8")

# Guardar CSV ligero con solo los IDs y su asignación de ecorregión para reutilizar sin volver a leer el ZIP de 50 GB
cols_out = ["idejemplar", "genero", "especie", "generovalido", "especievalida", "lon_num", "lat_num", "aniocolecta", "incertidumbreXY"]
if col_grp:
    cols_out.append(col_grp)
out_csv = downloads / "snib_pq_en_ecort08gw_v1.csv"
joined_u[cols_out].to_csv(out_csv, index=False, encoding="utf-8-sig")

print("\nGuardado en:", out_json)
print("Guardado en:", out_csv)
