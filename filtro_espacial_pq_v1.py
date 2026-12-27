import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_VERSION = "v1.0.0"

BASE_DIR = Path(r"C:\Users\duran\Downloads")
OUT_DIR = BASE_DIR / "auditoria_pq_salida"
OUT_DIR.mkdir(exist_ok=True)

# Bounding box continental amplio de México (criba inicial; refinar con polígono vectorial en v2)
LAT_MIN, LAT_MAX = 14.0, 33.0
LON_MIN, LON_MAX = -119.0, -86.0

ECOREGION_KEYWORDS = (
    "pine", "oak", "pinus", "quercus", "temperate", "conifer",
    "montane", "sierra madre", "trans-mexican", "mesófilo", "bosque"
)

# Proxy estatal solo para trazabilidad v1 en GBIF (no equivale a ecorregión SNIB)
ESTADOS_PROXY_PQ_GBIF = {
    "chihuahua", "durango", "jalisco", "michoacán", "michoacan",
    "méxico", "mexico", "oaxaca", "chiapas", "guerrero", "nuevo león",
    "nuevo leon", "sonora", "hidalgo", "puebla", "veracruz", "coahuila",
    "san luis potosí", "san luis potosi", "zacatecas", "morelos",
    "tlaxcala", "querétaro", "queretaro", "nayarit", "colima", "distrito federal",
    "ciudad de méxico", "ciudad de mexico",
}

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

def localizar_archivo_datos(zf: zipfile.ZipFile) -> str:
    candidatos = [
        n for n in zf.namelist()
        if n.lower().endswith((".csv", ".txt", ".tsv"))
        and not n.lower().endswith(("eml.xml", "meta.xml"))
    ]
    occ = [n for n in candidatos if Path(n).name.lower() == "occurrence.txt"]
    return occ[0] if occ else max(candidatos, key=lambda n: zf.getinfo(n).file_size)

def auditar_snib_pq_v1(nombre_zip: str, reinos_permitidos: set, max_incertidumbre_m: float = 10000.0) -> dict:
    ruta = BASE_DIR / nombre_zip
    embudo = Counter()
    embudo_por_reino = defaultdict(Counter)
    discrepancias_fungi = Counter()
    estados_pq = Counter()
    ecoregiones_pq = Counter()
    muestra_filas = []

    with zipfile.ZipFile(ruta, "r") as zf:
        target = localizar_archivo_datos(zf)
        with zf.open(target, "r") as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            header_line = stream.readline().rstrip("\r\n")
            delim = "\t" if header_line.count("\t") > header_line.count(",") else ","
            fieldnames = [c.strip() for c in next(csv.reader([header_line], delimiter=delim))]
            reader = csv.DictReader(stream, fieldnames=fieldnames, delimiter=delim)

            for row in reader:
                embudo["01_total"] += 1
                reino = (row.get("reinovalido") or "").strip()
                grupobio = (row.get("grupobio") or "").strip()

                # Registro explícito de discrepancias curatoriales Fungi/Hongos
                es_reino_fungi = (reino == "Fungi")
                es_gb_hongos = (grupobio == "Hongos")
                if es_reino_fungi and not es_gb_hongos:
                    discrepancias_fungi["reino_Fungi_sin_grupobio_Hongos"] += 1
                elif es_gb_hongos and not es_reino_fungi:
                    discrepancias_fungi["grupobio_Hongos_sin_reino_Fungi"] += 1

                if reino not in reinos_permitidos:
                    continue
                embudo["02_reino_objetivo"] += 1
                embudo_por_reino[reino]["02_reino_objetivo"] += 1

                pais = (row.get("paismapa") or "").strip().upper()
                if pais != "MEXICO":
                    continue
                embudo["03_pais_mexico"] += 1
                embudo_por_reino[reino]["03_pais_mexico"] += 1

                lat = parse_float(row.get("latitud"))
                lon = parse_float(row.get("longitud"))
                if not dentro_bbox_mx(lat, lon):
                    continue
                embudo["04_coord_valida_bbox_mx"] += 1
                embudo_por_reino[reino]["04_coord_valida_bbox_mx"] += 1

                inc = parse_float(row.get("incertidumbreXY"))
                if inc is not None and inc > max_incertidumbre_m:
                    continue
                embudo["05_incertidumbre_ok_o_na"] += 1
                embudo_por_reino[reino]["05_incertidumbre_ok_o_na"] += 1

                eco = (row.get("ecorregionterrestremapa") or "").strip()
                eco_low = eco.lower()
                if any(k in eco_low for k in ECOREGION_KEYWORDS):
                    embudo["06_senal_ecoregion_pq"] += 1
                    embudo_por_reino[reino]["06_senal_ecoregion_pq"] += 1
                    edo = (row.get("estadomapa") or "").strip()
                    estados_pq[edo] += 1
                    ecoregiones_pq[eco] += 1

                    if len(muestra_filas) < 5000:
                        muestra_filas.append({
                            "script_version": SCRIPT_VERSION,
                            "fuente": "SNIB",
                            "archivo": nombre_zip,
                            "idejemplar": (row.get("idejemplar") or "").strip(),
                            "version": (row.get("version") or "").strip(),
                            "aniocolecta": (row.get("aniocolecta") or "").strip(),
                            "reinovalido": reino,
                            "grupobio": grupobio,
                            "especievalida": (row.get("especievalida") or "").strip(),
                            "latitud": lat,
                            "longitud": lon,
                            "incertidumbreXY": inc,
                            "estadomapa": edo,
                            "ecorregionterrestremapa": eco,
                        })

    if muestra_filas:
        out_csv = OUT_DIR / f"pq_muestra_{Path(nombre_zip).stem}_{SCRIPT_VERSION}.csv"
        with out_csv.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(muestra_filas[0].keys()))
            writer.writeheader()
            writer.writerows(muestra_filas)

    return {
        "script_version": SCRIPT_VERSION,
        "criterio_paso_06": "texto_ecorregionterrestremapa_pq",
        "archivo": nombre_zip,
        "archivo_interno": target,
        "embudo": dict(embudo),
        "embudo_por_reino": {k: dict(v) for k, v in embudo_por_reino.items()},
        "discrepancias_fungi_grupobio": dict(discrepancias_fungi),
        "top_estados_pq": dict(estados_pq.most_common(15)),
        "top_ecoregiones_pq": dict(ecoregiones_pq.most_common(15)),
        "muestra_exportada": len(muestra_filas),
    }

def auditar_gbif_pq_v1(nombre_zip: str, max_incertidumbre_m: float = 10000.0) -> dict:
    ruta = BASE_DIR / nombre_zip
    embudo = Counter()
    embudo_por_reino = defaultdict(Counter)
    estados = Counter()
    estados_proxy = Counter()

    with zipfile.ZipFile(ruta, "r") as zf:
        target = localizar_archivo_datos(zf)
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
                embudo_por_reino[reino]["02_reino_objetivo"] += 1

                pais = (row.get("countryCode") or "").strip().upper()
                if pais != "MX":
                    continue
                embudo["03_pais_mx"] += 1
                embudo_por_reino[reino]["03_pais_mx"] += 1

                lat = parse_float(row.get("decimalLatitude"))
                lon = parse_float(row.get("decimalLongitude"))
                if not dentro_bbox_mx(lat, lon):
                    continue
                embudo["04_coord_valida_bbox_mx"] += 1
                embudo_por_reino[reino]["04_coord_valida_bbox_mx"] += 1

                if (row.get("hasGeospatialIssues") or "").strip().lower() == "true":
                    continue
                embudo["05_sin_issues_geo"] += 1
                embudo_por_reino[reino]["05_sin_issues_geo"] += 1

                inc = parse_float(row.get("coordinateUncertaintyInMeters"))
                if inc is not None and inc > max_incertidumbre_m:
                    continue
                embudo["06_incertidumbre_ok_o_na"] += 1
                embudo_por_reino[reino]["06_incertidumbre_ok_o_na"] += 1
                edo = (row.get("stateProvince") or "").strip()
                estados[edo] += 1

                if edo.lower() in ESTADOS_PROXY_PQ_GBIF:
                    embudo["06b_proxy_estado_mx_pq"] += 1
                    embudo_por_reino[reino]["06b_proxy_estado_mx_pq"] += 1
                    estados_proxy[edo] += 1

    return {
        "script_version": SCRIPT_VERSION,
        "criterio_paso_06": "incertidumbre_ok_sin_filtro_ecorregion_nativo",
        "criterio_paso_06b": "proxy_estatal_no_equivalente_a_snib",
        "archivo": nombre_zip,
        "archivo_interno": target,
        "embudo": dict(embudo),
        "embudo_por_reino": {k: dict(v) for k, v in embudo_por_reino.items()},
        "top_estados_gbif": dict(estados.most_common(15)),
        "top_estados_proxy_pq": dict(estados_proxy.most_common(15)),
    }

def main():
    reporte = {
        "meta": {
            "script_version": SCRIPT_VERSION,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "max_incertidumbre_m": 10000.0,
            "bbox_mx": [LAT_MIN, LAT_MAX, LON_MIN, LON_MAX],
            "nota_comparabilidad": "El paso 06 de SNIB usa ecorregionterrestremapa; GBIF no trae esa columna nativa y usa proxy estatal (06b) solo para trazabilidad v1.",
        },
        "snib_061552": auditar_snib_pq_v1("SNIBEjemplares_20261225_061552.zip", {"Plantae", "Fungi"}),
        "snib_061825": auditar_snib_pq_v1("SNIBEjemplares_20261225_061825.zip", {"Fungi"}),
        "gbif_2026": auditar_gbif_pq_v1("0016551-261214114630708.zip"),
    }
    out_json = OUT_DIR / f"embudo_espacial_pq_{SCRIPT_VERSION}.json"
    out_json.write_text(json.dumps(reporte, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in reporte.items():
        if k == "meta":
            continue
        print(f"=== {k} ({v['script_version']}) ===")
        print("  embudo:", v["embudo"])
        print("  por_reino:", v["embudo_por_reino"])
        if "discrepancias_fungi_grupobio" in v:
            print("  discrepancias_fungi_grupobio:", v["discrepancias_fungi_grupobio"])
    print(f"\nGuardado en: {out_json}")

if __name__ == "__main__":
    main()
