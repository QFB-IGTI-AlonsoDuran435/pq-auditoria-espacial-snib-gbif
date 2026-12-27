from pathlib import Path
import hashlib
import struct
import numpy as np
import pandas as pd

base_dir = Path(r"C:\Users\duran\Downloads\capas_base\lambert")
shp_path = base_dir / "ecort08gw.shp"
bbox = struct.unpack("<4d", shp_path.read_bytes()[36:68])  # (xmin, ymin, xmax, ymax)

gbif_path = base_dir / "gbif_raw.csv"       # o .parquet / .tsv
snib_path = base_dir / "snib_raw.csv"       # o .parquet / .tsv

# Ajusta estos nombres según tus exportaciones reales
MAP_GBIF = {"id": "gbifID", "taxon": "scientificName", "lon": "decimalLongitude", "lat": "decimalLatitude", "unc": "coordinateUncertaintyInMeters"}
MAP_SNIB = {"id": "idnombre", "taxon": "nombrevalid", "lon": "longitud", "lat": "latitud", "unc": "incertidumbre"}

def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_table(path: Path) -> pd.DataFrame:
    suf = path.suffix.lower()
    if suf == ".parquet":
        return pd.read_parquet(path)
    if suf == ".tsv":
        return pd.read_csv(path, sep="\t", low_memory=False)
    return pd.read_csv(path, low_memory=False)

def audit_source(path: Path, col_map: dict, fuente: str):
    raw = load_table(path)
    n_raw = len(raw)

    df = pd.DataFrame({
        "fuente": fuente,
        "id_origen": raw[col_map["id"]].astype(str) if col_map["id"] in raw else raw.index.astype(str),
        "taxon_raw": raw[col_map["taxon"]].astype(str).str.strip() if col_map["taxon"] in raw else "",
        "lon": pd.to_numeric(raw[col_map["lon"]], errors="coerce") if col_map["lon"] in raw else np.nan,
        "lat": pd.to_numeric(raw[col_map["lat"]], errors="coerce") if col_map["lat"] in raw else np.nan,
        "unc_m": pd.to_numeric(raw[col_map["unc"]], errors="coerce") if col_map["unc"] in raw else np.nan,
    })

    sin_coords = df["lon"].isna() | df["lat"].isna()
    coords_inv = (~sin_coords) & ((df["lon"].abs() > 180) | (df["lat"].abs() > 90) | ((df["lon"] == 0) & (df["lat"] == 0)))
    fuera_bbox = (~sin_coords) & (~coords_inv) & ~(
        df["lon"].between(bbox[0], bbox[2]) & df["lat"].between(bbox[1], bbox[3])
    )
    sin_taxon = df["taxon_raw"].isin(["", "nan", "None", "NA"])

    df["estado_filtro"] = np.select(
        [sin_coords, coords_inv, fuera_bbox, sin_taxon],
        ["sin_coords", "coords_invalidas", "fuera_bbox", "sin_taxon"],
        default="valido",
    )

    valid_geo = df[df["estado_filtro"] == "valido"].copy()
    n_geo = len(valid_geo)

    # Deduplicación interna conservadora (misma fuente + taxón crudo + celda ~1 km)
    valid_geo["clave_dedup"] = (
        valid_geo["taxon_raw"].str.lower() + "|"
        + valid_geo["lon"].round(2).astype(str) + "|"
        + valid_geo["lat"].round(2).astype(str)
    )
    n_dup_int = int(valid_geo.duplicated("clave_dedup").sum())
    neto = valid_geo.drop_duplicates("clave_dedup").copy()
    n_neto = len(neto)

    cascada = {
        "fuente": fuente,
        "sha256_12": file_sha256(path)[:12],
        "n_crudo": n_raw,
        "sin_coords": int(sin_coords.sum()),
        "coords_invalidas": int(coords_inv.sum()),
        "fuera_bbox": int(fuera_bbox.sum()),
        "sin_taxon": int(sin_taxon.sum()),
        "n_geo_valido": n_geo,
        "duplicados_internos": n_dup_int,
        "n_neto_unico": n_neto,
        "pct_neto_sobre_crudo": round((n_neto / n_raw * 100) if n_raw else 0.0, 2),
    }
    return df, neto, cascada

rows_cascada = []
dfs_audit, dfs_netos = [], []

for p, m, name in [(gbif_path, MAP_GBIF, "GBIF"), (snib_path, MAP_SNIB, "SNIB-CONABIO")]:
    if p.exists():
        d_all, d_net, casc = audit_source(p, m, name)
        dfs_audit.append(d_all)
        dfs_netos.append(d_net)
        rows_cascada.append(casc)
    else:
        print(f"[AVISO] No se encontró {p}")

if rows_cascada:
    tabla_denom = pd.DataFrame(rows_cascada)
    tabla_denom.to_csv(base_dir / "tabla_denominadores_gbif_snib.csv", index=False, encoding="utf-8-sig")
    pd.concat(dfs_audit, ignore_index=True).to_parquet(base_dir / "ocurrencias_auditadas.parquet", index=False)
    pd.concat(dfs_netos, ignore_index=True).to_parquet(base_dir / "ocurrencias_netas_fuente.parquet", index=False)
    print(tabla_denom.to_string(index=False))
