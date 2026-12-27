from pathlib import Path
import hashlib
import struct
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.patches import Patch

base_dir = Path(r"C:\Users\duran\Downloads\capas_base\lambert")
shp_path = base_dir / "ecort08gw.shp"
dbf_path = base_dir / "ecort08gw.dbf"

# 1. Hash de auditoría del archivo principal
sha256_shp = hashlib.sha256(shp_path.read_bytes()).hexdigest()

# 2. Leer tabla DBF a DataFrame (cp1252 suele conservar acentos en capas de INEGI)
def read_dbf(path: Path) -> pd.DataFrame:
    data = path.read_bytes()
    nrec, hlen, rlen = struct.unpack("<IHH", data[4:12])
    fields = []
    for i in range(32, hlen - 1, 32):
        if data[i] == 0x0D:
            break
        name = data[i:i+11].split(b"\x00")[0].decode("latin1")
        typ = chr(data[i+11])
        length = data[i+16]
        fields.append((name, typ, length))
    rows = []
    pos = hlen
    for _ in range(nrec):
        rec = data[pos:pos + rlen]
        pos += rlen
        if not rec or rec[0] == 0x2A:  # registro borrado
            continue
        off = 1
        row = {}
        for name, typ, length in fields:
            raw = rec[off:off + length].decode("cp1252", errors="replace").strip()
            off += length
            if typ in ("N", "F"):
                try:
                    row[name] = float(raw) if raw else None
                except ValueError:
                    row[name] = raw
            else:
                row[name] = raw
        rows.append(row)
    return pd.DataFrame(rows)

# 3. Leer geometrías de polígonos del SHP (tipo 5)
def read_shp_polygons(path: Path):
    data = path.read_bytes()
    bbox = struct.unpack("<4d", data[36:68])
    pos = 100
    geoms = []
    while pos < len(data):
        rec_num, content_len_words = struct.unpack(">2i", data[pos:pos+8])
        pos += 8
        content_len = content_len_words * 2
        shape_type = struct.unpack("<i", data[pos:pos+4])[0]
        if shape_type == 5:  # Polygon
            num_parts, num_points = struct.unpack("<2i", data[pos+36:pos+44])
            parts_off = pos + 44
            parts = list(struct.unpack(f"<{num_parts}i", data[parts_off:parts_off + 4*num_parts]))
            pts_off = parts_off + 4*num_parts
            pts = struct.unpack(f"<{num_points*2}d", data[pts_off:pts_off + 16*num_points])
            coords = [(pts[i], pts[i+1]) for i in range(0, len(pts), 2)]
            parts.append(num_points)
            rings = [coords[parts[j]:parts[j+1]] for j in range(num_parts)]
            geoms.append(rings)
        else:
            geoms.append([])
        pos += content_len
    return bbox, geoms

df = read_dbf(dbf_path)
bbox, geoms = read_shp_polygons(shp_path)

# Columna de categoría para colorear (puedes cambiar a "DESECON2" si prefieres más detalle)
col_cat = "DESECON1"
df[col_cat] = df[col_cat].replace("", "Sin dato").fillna("Sin dato").astype(str).str.strip()

# 4. Exportar tabla resumen auditable
resumen = (
    df.groupby(col_cat, dropna=False)
    .size()
    .reset_index(name="poligonos")
    .sort_values("poligonos", ascending=False)
)
resumen.to_csv(base_dir / "resumen_ecort08gw.csv", index=False, encoding="utf-8-sig")

# 5. Asignar colores sobrios a cada categoría
cats = resumen[col_cat].tolist()
cmap = plt.get_cmap("tab20")
color_map = {c: cmap(i % 20) for i, c in enumerate(cats)}

polys = []
facecolors = []
for cat, rings in zip(df[col_cat], geoms):
    c = color_map.get(cat, (0.7, 0.7, 0.7, 1.0))
    for ring in rings:
        if len(ring) >= 3:
            polys.append(ring)
            facecolors.append(c)

# 6. Dibujar y guardar el mapa
fig, ax = plt.subplots(figsize=(12, 8), dpi=300)
collection = PolyCollection(
    polys,
    facecolors=facecolors,
    edgecolors="#444444",
    linewidths=0.2,
    antialiased=True,
)
ax.add_collection(collection)
ax.set_xlim(bbox[0] - 0.5, bbox[2] + 0.5)
ax.set_ylim(bbox[1] - 0.5, bbox[3] + 0.5)
ax.set_aspect("equal", adjustable="box")
ax.set_axis_off()

# Leyenda fuera del mapa para no tapar polígonos
handles = [Patch(facecolor=color_map[c], edgecolor="#444444", linewidth=0.3, label=c) for c in cats[:20]]
ax.legend(
    handles=handles,
    title=col_cat,
    loc="center left",
    bbox_to_anchor=(1.01, 0.5),
    fontsize=7.5,
    title_fontsize=8.5,
    frameon=True,
    facecolor="#fafafa",
    edgecolor="#cccccc",
)

ax.set_title(
    f"ecort08gw — {col_cat} (n = {len(df)} polígonos)",
    fontsize=12,
    pad=12,
    color="#222222",
)

nota = (
    f"CRS origen: GCS_WGS_1984 (EPSG:4326)\n"
    f"BBox: ({bbox[0]:.2f}, {bbox[1]:.2f}) a ({bbox[2]:.2f}, {bbox[3]:.2f})\n"
    f"SHA-256 (.shp): {sha256_shp[:12]}..."
)
ax.text(
    0.01, 0.02, nota,
    transform=ax.transAxes,
    ha="left", va="bottom",
    fontsize=7.5,
    color="#222222",
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#f4f4f4", edgecolor="#999999"),
)

plt.tight_layout()
out_png = base_dir / "mapa_ecort08gw.png"
plt.savefig(out_png, dpi=300, bbox_inches="tight")
print("Listo:", out_png)
print("Resumen CSV:", base_dir / "resumen_ecort08gw.csv")
print("Categorías únicas en", col_cat, ":", len(cats))
