from pathlib import Path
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

esquemas = {}
for zp in zips:
    if not zp.exists():
        continue
    with zipfile.ZipFile(zp, "r") as zf:
        datos = [i for i in zf.infolist() if not i.is_dir() and i.filename.lower().endswith((".csv", ".tsv", ".txt"))]
        objetivo = max(datos, key=lambda x: x.file_size)
        with zf.open(objetivo.filename, "r") as raw_stream:
            text_stream = io.TextIOWrapper(raw_stream, encoding="utf-8-sig", errors="replace", newline="")
            df_sample = pd.read_csv(text_stream, nrows=5, low_memory=False)
        cols = list(df_sample.columns)
        esquemas[zp.name] = cols
        print(f"=== {zp.name} ({objetivo.filename}) — {len(cols)} cols ===")
        for idx, c in enumerate(cols, 1):
            print(f"{idx:2d}. {c}")
        print()

base_key = next(iter(esquemas))
base_cols = esquemas[base_key]
print("Comparación de esquema contra", base_key)
for k, cols in esquemas.items():
    print(f"  {k}: igual_en_orden={cols == base_cols}, mismo_conjunto={set(cols) == set(base_cols)}")

# Guardar referencia en JSON/TXT para el manuscrito
out_txt = downloads / "encabezados_snib_v1.txt"
with out_txt.open("w", encoding="utf-8") as f:
    for idx, c in enumerate(base_cols, 1):
        f.write(f"{idx:2d}. {c}\n")
print("\nGuardado en:", out_txt)
