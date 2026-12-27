import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

BASE_DIR = Path(r"C:\Users\duran\Downloads")
OUT_DIR = BASE_DIR / "auditoria_pq_salida"
OUT_DIR.mkdir(exist_ok=True)

# Bounding box amplio de México para criba inicial (luego refinar con polígono/INEGI)
LAT_MIN, LAT_MAX = 14.0, 33.0
LON_MIN, LON_MAX = -119.0, -86.0

ECOREGION_KEYWORDS = (
    "pine", "oak", "pinus", "quercus", "temperate", "conifer",
    "montane", "sierra madre", "trans-mexican", "mesófilo", "bosque"
)

def parse_float(val: str):
    try:
        x = float((val or "").strip().replace(",", "."))
        if x == 0.0:
            return None
        return x
    except ValueError:
        return None

def dentro_bbox_mx(lat, lon) -> bool:
    return (
        lat is not None and lon is not None
        and LAT_MIN <= lat <= LAT_MAX
        and LON_MIN <= lon <= LON_MAX
    )

def auditar_snib_pq(nombre_zip: str, reinos_permitidos: set, max_incertidumbre_m: float = 10000.0) -> dict:
    ruta = BASE_DIR / nombre_zip
    embudo = Counter()
    estados_pq = Counter()
    ecoregiones_pq = Counter()
    muestra_filas = []

    with zipfile.ZipFile(ruta, "r") as zf:
        candidatos = [
            n for n in zf.namelist()
            if n.lower().endswith((".csv", ".txt", ".tsv"))
            and not n.lower().endswith(("eml.xml", "meta.xml"))
        ]
        target = max(candidatos, key=lambda n: zf.getinfo(n).file_size)

        with zf.open(target, "r") as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            header_line = stream.readline().rstrip("\r\n")
            delim = "\t" if header_line.count("\t") > header_line.count(",") else ","
            fieldnames = [c.strip() for c in next(csv.reader([header_line], delimiter=delim))]
            reader = csv.DictReader(stream, fieldnames=fieldnames, delimiter=delim)

            for row in reader:
                embudo["01_total"] += 1
                reino = (row.get("reinovalido") or "").strip()
                if reino not in reinos_permitidos:
                    continue
                embudo["02_reino_objetivo"] += 1

                pais = (row.get("paismapa") or "").strip().upper()
                if pais != "MEXICO":
                    continue
                embudo["03_pais_mexico"] += 1

                lat = parse_float(row.get("latitud"))
                lon = parse_float(row.get("longitud"))
                if not dentro_bbox_mx(lat, lon):
                    continue
                embudo["04_coord_valida_bbox_mx"] += 1

                inc = parse_float(row.get("incertidumbreXY"))
                if inc is not None and inc > max_incertidumbre_m:
                    continue
                embudo["05_incertidumbre_ok_o_na"] += 1

                eco = (row.get("ecorregionterrestremapa") or "").strip()
                eco_low = eco.lower()
                if any(k in eco_low for k in ECOREGION_KEYWORDS):
                    embudo["06_senal_ecoregion_pq"] += 1
                    edo = (row.get("estadomapa") or "").strip()
                    estados_pq[edo] += 1
                    ecoregiones_pq[eco] += 1

                    if len(muestra_filas) < 5000:
                        muestra_filas.append({
                            "fuente": "SNIB",
                            "archivo": nombre_zip,
                            "idejemplar": (row.get("idejemplar") or "").strip(),
                            "version": (row.get("version") or "").strip(),
                            "aniocolecta": (row.get("aniocolecta") or "").strip(),
                            "reinovalido": reino,
                            "especievalida": (row.get("especievalida") or "").strip(),
                            "latitud": lat,
                            "longitud": lon,
                            "incertidumbreXY": inc,
                            "estadomapa": edo,
                            "ecorregionterrestremapa": eco,
                        })

    if muestra_filas:
        out_csv = OUT_DIR / f"pq_muestra_{Path(nombre_zip).stem}.csv"
        with out_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(muestra_filas[0].keys()))
            writer.writeheader()
            writer.writerows(muestra_filas)

    return {
        "archivo": nombre_zip,
        "embudo": dict(embudo),
        "top_estados_pq": dict(estados_pq.most_common(15)),
        "top_ecoregiones_pq": dict(ecoregiones_pq.most_common(15)),
        "muestra_exportada": len(muestra_filas),
    }

def auditar_gbif_pq(nombre_zip: str, max_incertidumbre_m: float = 10000.0) -> dict:
    ruta = BASE_DIR / nombre_zip
    embudo = Counter()
    estados = Counter()

    with zipfile.ZipFile(ruta, "r") as zf:
        candidatos = [
            n for n in zf.namelist()
            if n.lower().endswith((".csv", ".txt", ".tsv"))
            and not n.lower().endswith(("eml.xml", "meta.xml"))
        ]
        occ = [n for n in candidatos if Path(n).name.lower() == "occurrence.txt"]
        target = occ[0] if occ else max(candidatos, key=lambda n: zf.getinfo(n).file_size)

        with zf.open(target, "r") as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            header_line = stream.readline().rstrip("\r\n")
            delim = "\t" if header_line.count("\t") > header_line.count(",") else ","
            fieldnames = [c.strip() for c in next(csv.reader([header_line], delimiter=delim))]
            reader = csv.DictReader(stream, fieldnames=fieldnames, delimiter=delim)

            for row in reader:
                embudo["01_total"] += 1
                reino = (row.get("kingdom") or "").strip()
                if reino not in {"Plantae", "Fungi"}:
                    continue
                embudo["02_reino_objetivo"] += 1

                pais = (row.get("countryCode") or "").strip().upper()
                if pais != "MX":
                    continue
                embudo["03_pais_mx"] += 1

                lat = parse_float(row.get("decimalLatitude"))
                lon = parse_float(row.get("decimalLongitude"))
                if not dentro_bbox_mx(lat, lon):
                    continue
                embudo["04_coord_valida_bbox_mx"] += 1

                if (row.get("hasGeospatialIssues") or "").strip().lower() == "true":
                    continue
                embudo["05_sin_issues_geo"] += 1

                inc = parse_float(row.get("coordinateUncertaintyInMeters"))
                if inc is not None and inc > max_incertidumbre_m:
                    continue
                embudo["06_incertidumbre_ok_o_na"] += 1
                estados[(row.get("stateProvince") or "").strip()] += 1

    return {
        "archivo": nombre_zip,
        "embudo": dict(embudo),
        "top_estados_gbif": dict(estados.most_common(15)),
    }

def main():
    reporte = {
        "snib_061552": auditar_snib_pq("SNIBEjemplares_20261225_061552.zip", {"Plantae", "Fungi"}),
        "snib_061825": auditar_snib_pq("SNIBEjemplares_20261225_061825.zip", {"Fungi"}),
        "gbif_2026": auditar_gbif_pq("0016551-261214114630708.zip"),
    }
    out_json = OUT_DIR / "embudo_espacial_pq.json"
    out_json.write_text(json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in reporte.items():
        print(f"=== {k} ===")
        print("  embudo:", v["embudo"])
    print(f"\nGuardado en: {out_json}")

if __name__ == "__main__":
    main()
