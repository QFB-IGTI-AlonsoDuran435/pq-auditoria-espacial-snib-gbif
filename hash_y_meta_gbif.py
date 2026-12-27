import hashlib
import os
import re
import zipfile
from datetime import datetime

BASE = r"C:\Users\duran\Downloads"
ZIP_PATH = os.path.join(BASE, "0016551-261214114630708.zip")
MAN_PATH = os.path.join(BASE, "manifiesto_articulo3_sha256.txt")

ARCHIVOS = [
    "0016551-261214114630708.zip",
    "auditoria_gbif_v1.py",
    "cruce_ecort08gw_gbif_v1_shapely.py",
    "gbif_pq_en_ecort08gw_v1.csv",
    "cruce_ecort08gw_gbif_v1.json",
]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lineas = [f"\n--- BLOQUE GBIF PQ ({stamp}) ---"]

    for name in ARCHIVOS:
        full = os.path.join(BASE, name)
        if os.path.exists(full):
            digest = sha256_file(full)
            size = os.path.getsize(full)
            line = f"{digest}  {name}  ({size} bytes)"
            lineas.append(line)
            print(line)

    with open(MAN_PATH, "a", encoding="utf-8", newline="\n") as mf:
        mf.write("\n".join(lineas) + "\n")

    print("\n--- ARCHIVOS EN ZIP ---")
    with zipfile.ZipFile(ZIP_PATH) as zf:
        for info in zf.infolist():
            print(f"{info.filename}\t{info.file_size} bytes")

        for name in zf.namelist():
            if re.search(r"metadata\.xml|eml\.xml|citation|dataset", name, re.I):
                info = zf.getinfo(name)
                if 0 < info.file_size < 5_000_000:
                    txt = zf.read(name).decode("utf-8", errors="replace")
                    dois = sorted(set(re.findall(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", txt)))
                    uuids = sorted(
                        set(
                            m.lower()
                            for m in re.findall(
                                r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
                                txt,
                            )
                        )
                    )
                    print(f"\nEntrada: {name}")
                    print(f"DOIs: {', '.join(dois) if dois else '(ninguno)'}")
                    print(f"UUIDs únicos: {len(uuids)}")


if __name__ == "__main__":
    main()
