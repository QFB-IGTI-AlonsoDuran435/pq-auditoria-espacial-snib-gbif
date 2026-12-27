from pathlib import Path
import csv
import hashlib
import io
import zipfile
import pandas as pd

downloads = Path(r"C:\Users\duran\Downloads")
zips = [
    downloads / "SNIBEjemplares_20261225_001012.zip",
    downloads / "SNIBEjemplares_20261225_002033.zip",
    downloads / "SNIBEjemplares_20261225_061552.zip",
    downloads / "SNIBEjemplares_20261225_061825.zip",
]

def sha256_streaming(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()

def detectar_sep_y_enc(sample_bytes: bytes):
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            texto = sample_bytes.decode(enc, errors="strict")
            primera = texto.splitlines()[0] if texto.splitlines() else ""
            sep = "\t" if primera.count("\t") > primera.count(",") else ","
            return enc, sep
        except UnicodeDecodeError:
            continue
    return "latin1", ","

filas = []
for zp in zips:
    if not zp.exists():
        filas.append({"zip": zp.name, "estado": "no_encontrado"})
        continue

    sha_zip = sha256_streaming(zp)[:12]
    with zipfile.ZipFile(zp, "r") as zf:
        miembros = [i for i in zf.infolist() if not i.is_dir()]
        datos = [i for i in miembros if i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
        if not datos:
            filas.append({"zip": zp.name, "sha256_12": sha_zip, "n_archivos_datos": 0, "estado": "sin_tabla"})
            continue

        objetivo = max(datos, key=lambda x: x.file_size)

        with zf.open(objetivo.filename, "r") as raw_stream:
            muestra_bytes = raw_stream.read(262_144)
        enc, sep = detectar_sep_y_enc(muestra_bytes)

        # Conteo de líneas en streaming sin acumular en RAM
        n_lineas = 0
        with zf.open(objetivo.filename, "r") as raw_stream:
            text_stream = io.TextIOWrapper(raw_stream, encoding=enc, errors="replace", newline="")
            for _ in text_stream:
                n_lineas += 1
        n_filas_aprox = max(0, n_lineas - 1)

        # Encabezado y muestra ligera para detectar columnas
        with zf.open(objetivo.filename, "r") as raw_stream:
            text_stream = io.TextIOWrapper(raw_stream, encoding=enc, errors="replace", newline="")
            df_head = pd.read_csv(text_stream, sep=sep, nrows=5000, low_memory=False)

        cols_low = {c.lower(): c for c in df_head.columns}
        col_lon = next((cols_low[k] for k in ("longitud", "decimallongitude", "lon", "x") if k in cols_low), None)
        col_lat = next((cols_low[k] for k in ("latitud", "decimallatitude", "lat", "y") if k in cols_low), None)
        col_tax = next((cols_low[k] for k in ("nombrevalid", "species", "scientificname", "taxon") if k in cols_low), None)

        filas.append({
            "zip": zp.name,
            "sha256_12": sha_zip,
            "archivo_interno": objetivo.filename,
            "tam_descomprimido_mb": round(objetivo.file_size / (1024 * 1024), 2),
            "enc": enc,
            "sep": repr(sep),
            "n_filas_aprox": n_filas_aprox,
            "n_cols": len(df_head.columns),
            "col_lon": col_lon,
            "col_lat": col_lat,
            "col_taxon": col_tax,
        })

res = pd.DataFrame(filas)
out_csv = downloads / "inventario_zips_snib.csv"
res.to_csv(out_csv, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
print(res.to_string(index=False))
print("\nGuardado en:", out_csv)
