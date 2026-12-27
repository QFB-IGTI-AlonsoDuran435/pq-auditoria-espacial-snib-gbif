import csv
import io
import json
import zipfile
from collections import Counter

ZIP_PATH = r"C:\Users\duran\Downloads\0016551-261214114630708.zip"
OUT_JSON = r"C:\Users\duran\Downloads\auditoria_gbif_v1.json"

LON_BOUNDS = (-118.3660, -86.7107)
LAT_BOUNDS = (14.5340, 32.7174)

COLS_TARGET = [
    "gbifID",
    "occurrenceID",
    "genus",
    "acceptedGenus",
    "taxonRank",
    "decimalLatitude",
    "decimalLongitude",
    "coordinateUncertaintyInMeters",
    "basisOfRecord",
    "year",
    "datasetKey",
]

def parse_float(val):
    try:
        return float(val)
    except (TypeError, ValueError):
        return None

def main():
    total = 0
    gbif_ids_vistas = 0
    con_coords = 0
    cero_cero = 0
    en_bbox = 0
    pq_bbox = 0

    genus_cnt = Counter()
    acc_genus_cnt = Counter()
    bor_cnt = Counter()
    pq_bbox_acc = Counter()

    with zipfile.ZipFile(ZIP_PATH) as zf:
        with zf.open("occurrence.txt") as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            reader = csv.DictReader(text, delimiter="\t")
            present_cols = [c for c in COLS_TARGET if c in (reader.fieldnames or [])]
            print("Columnas detectadas:", present_cols)

            for row in reader:
                total += 1
                if row.get("gbifID"):
                    gbif_ids_vistas += 1

                g = (row.get("genus") or "").strip()
                ag = (row.get("acceptedGenus") or "").strip()
                bor = (row.get("basisOfRecord") or "").strip()

                genus_cnt[g or "<VACIO>"] += 1
                acc_genus_cnt[ag or "<VACIO>"] += 1
                bor_cnt[bor or "<VACIO>"] += 1

                lon = parse_float(row.get("decimalLongitude"))
                lat = parse_float(row.get("decimalLatitude"))

                if lon is not None and lat is not None:
                    con_coords += 1
                    if lon == 0.0 and lat == 0.0:
                        cero_cero += 1
                    if LON_BOUNDS[0] <= lon <= LON_BOUNDS[1] and LAT_BOUNDS[0] <= lat <= LAT_BOUNDS[1]:
                        en_bbox += 1
                        if g in ("Pinus", "Quercus") or ag in ("Pinus", "Quercus"):
                            pq_bbox += 1
                            pq_bbox_acc[ag or g or "<VACIO>"] += 1

                if total % 250000 == 0:
                    print(f"  filas procesadas: {total:,}")

    resumen = {
        "archivo": ZIP_PATH,
        "total_filas": total,
        "gbifID_no_vacios": gbif_ids_vistas,
        "con_coords": con_coords,
        "coords_0_0": cero_cero,
        "en_bbox_mexico": en_bbox,
        "pq_en_bbox_union_genus_acceptedGenus": pq_bbox,
        "top_basisOfRecord": dict(bor_cnt.most_common(15)),
        "top_genus": dict(genus_cnt.most_common(15)),
        "top_acceptedGenus": dict(acc_genus_cnt.most_common(15)),
        "pq_bbox_por_acceptedGenus": dict(pq_bbox_acc.most_common()),
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(resumen, fh, indent=2, ensure_ascii=False)

    print(json.dumps(resumen, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
