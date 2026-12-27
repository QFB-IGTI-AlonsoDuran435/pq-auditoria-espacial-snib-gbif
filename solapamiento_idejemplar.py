import csv
import io
import json
import zipfile
from pathlib import Path

BASE_DIR = Path(r"C:\Users\duran\Downloads")

ARCHIVOS = {
    "061552": "SNIBEjemplares_20261225_061552.zip",
    "061825": "SNIBEjemplares_20261225_061825.zip",
    "002033": "SNIBEjemplares_20261225_002033.zip",
}

def detectar_delimitador(header_line: str) -> str:
    return "\t" if header_line.count("\t") > header_line.count(",") else ","

def extraer_ids_fungi(zip_path: Path, filtrar_reino_fungi: bool = True) -> dict:
    ids = set()
    filas_leidas = 0
    filas_fungi = 0
    ids_no_numericos = 0
    versiones = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        candidatos = [
            n for n in zf.namelist()
            if n.lower().endswith((".csv", ".txt", ".tsv"))
            and not n.lower().endswith(("eml.xml", "meta.xml"))
        ]
        target = max(candidatos, key=lambda n: zf.getinfo(n).file_size)

        with zf.open(target, "r") as raw:
            stream = io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")
            header_line = stream.readline().rstrip("\r\n")
            delim = detectar_delimitador(header_line[:4096])
            fieldnames = [c.strip() for c in next(csv.reader([header_line], delimiter=delim))]
            reader = csv.DictReader(stream, fieldnames=fieldnames, delimiter=delim)

            for row in reader:
                filas_leidas += 1
                reino = (row.get("reinovalido") or "").strip()
                grupobio = (row.get("grupobio") or "").strip()
                es_fungi = (reino == "Fungi") or (grupobio == "Hongos")

                if filtrar_reino_fungi and not es_fungi:
                    continue

                filas_fungi += 1
                ver = (row.get("version") or "").strip() or "SIN_VERSION"
                versiones[ver] = versiones.get(ver, 0) + 1

                raw_id = (row.get("idejemplar") or "").strip()
                if raw_id.isdigit():
                    ids.add(int(raw_id))
                elif raw_id:
                    ids_no_numericos += 1
                    ids.add(raw_id)

    return {
        "filas_leidas": filas_leidas,
        "filas_fungi": filas_fungi,
        "ids_unicos": len(ids),
        "ids_no_numericos": ids_no_numericos,
        "versiones": versiones,
        "_ids": ids,
    }

def pct(parte: int, total: int) -> float:
    return round((parte / total) * 100, 2) if total else 0.0

def main():
    conjuntos = {}
    resumen = {}

    for clave, nombre in ARCHIVOS.items():
        ruta = BASE_DIR / nombre
        if not ruta.exists():
            print(f"[AVISO] No existe: {ruta}")
            continue
        print(f"Extrayendo idejemplar de {nombre}...")
        data = extraer_ids_fungi(ruta, filtrar_reino_fungi=True)
        conjuntos[clave] = data.pop("_ids")
        resumen[clave] = data

    pares = [("061552", "061825"), ("061552", "002033"), ("061825", "002033")]
    intersecciones = {}
    for a, b in pares:
        if a in conjuntos and b in conjuntos:
            inter = len(conjuntos[a] & conjuntos[b])
            intersecciones[f"{a}_inter_{b}"] = {
                "interseccion": inter,
                f"pct_de_{a}": pct(inter, len(conjuntos[a])),
                f"pct_de_{b}": pct(inter, len(conjuntos[b])),
            }

    triple = 0
    if len(conjuntos) == 3:
        triple = len(conjuntos["061552"] & conjuntos["061825"] & conjuntos["002033"])

    salida = {
        "resumen_por_archivo": resumen,
        "intersecciones_pares": intersecciones,
        "interseccion_triple_061552_061825_002033": triple,
    }

    out_path = BASE_DIR / "solapamiento_fungi_snib.json"
    out_path.write_text(json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== RESUMEN IDEJEMPLAR (FUNGI) ===")
    for k, v in resumen.items():
        print(f"  {k}: filas_fungi={v['filas_fungi']} | ids_unicos={v['ids_unicos']} | versiones={v['versiones']}")
    print("\n=== INTERSECCIONES ===")
    for k, v in intersecciones.items():
        print(f"  {k}: {v}")
    print(f"  interseccion_triple: {triple}")
    print(f"\nGuardado en: {out_path}")

if __name__ == "__main__":
    main()
