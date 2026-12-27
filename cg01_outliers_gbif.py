from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon as MplPolygon
from pyproj import CRS, Transformer
import shapefile
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform

outliers = [
    {"gbifID": "6352946611", "genero": "Quercus", "lon": -110.331396, "lat": 24.193086, "unc_m": 30112.0},
    {"gbifID": "6159648935", "genero": "Quercus", "lon": -116.934935, "lat": 32.012291, "unc_m": 29146.0},
    {"gbifID": "6552010792", "genero": "Quercus", "lon": -110.001953, "lat": 24.187607, "unc_m": 30112.0},
    {"gbifID": "6188418376", "genero": "Pinus",   "lon": -105.351949, "lat": 20.533229, "unc_m": 30472.0},
]

shp_path = Path(r"C:\Users\duran\Downloads\capas_base\geo\ecort08cw.shp")
if not shp_path.exists():
    raise FileNotFoundError(f"No encontré {shp_path}")

prj_path = shp_path.with_suffix(".prj")
if prj_path.exists():
    shp_crs = CRS.from_wkt(prj_path.read_text(encoding="utf-8", errors="ignore"))
else:
    shp_crs = CRS.from_epsg(4326)

target_crs = CRS.from_epsg(6372)  # Métrico para México (ITRF2008 / CCL)
wgs84_to_shp = Transformer.from_crs("EPSG:4326", shp_crs, always_xy=True).transform
wgs84_to_m = Transformer.from_crs("EPSG:4326", target_crs, always_xy=True).transform
shp_to_m = Transformer.from_crs(shp_crs, target_crs, always_xy=True).transform

sf = shapefile.Reader(str(shp_path), encoding="latin1", encodingErrors="replace")
registros_shp = [
    (shp.bbox, shp.__geo_interface__)
    for shp in sf.iterShapes()
]

NAVY_FIG = "#0B1F3A"
NAVY_AX = "#102B4E"

fig, axes = plt.subplots(2, 2, figsize=(9.5, 7.5))
fig.patch.set_facecolor(NAVY_FIG)

for ax, row in zip(axes.flat, outliers):
    ax.set_facecolor(NAVY_AX)

    x, y = wgs84_to_m(row["lon"], row["lat"])
    px, py = wgs84_to_shp(row["lon"], row["lat"])
    r = row["unc_m"]
    pad = 45000.0
    ventana_m = box(x - pad, y - pad, x + pad, y + pad)

    margin = 0.75 if shp_crs.is_geographic else 80000.0
    min_x, max_x = px - margin, px + margin
    min_y, max_y = py - margin, py + margin

    for bbox, geo in registros_shp:
        if bbox[2] < min_x or bbox[0] > max_x or bbox[3] < min_y or bbox[1] > max_y:
            continue
        poly = shape(geo)
        if not poly.is_valid:
            poly = poly.buffer(0)
        poly_m = shp_transform(shp_to_m, poly)
        inter = poly_m.intersection(ventana_m)
        if inter.is_empty:
            continue
        geoms = list(inter.geoms) if hasattr(inter, "geoms") else [inter]
        for g in geoms:
            if g.geom_type == "Polygon" and not g.exterior.is_empty:
                ax.add_patch(
                    MplPolygon(
                        list(g.exterior.coords),
                        closed=True,
                        facecolor="#EFEAE4",
                        edgecolor="#6E3B34",
                        linewidth=0.8,
                        zorder=2,
                    )
                )

    ax.add_patch(
        Circle(
            (x, y),
            r,
            fill=False,
            linestyle="--",
            edgecolor="#F4A261",
            linewidth=1.4,
            zorder=4,
        )
    )
    ax.scatter(
        [x],
        [y],
        color="#E63946",
        edgecolors="#FFFFFF",
        linewidths=0.8,
        s=48,
        zorder=5,
    )

    ax.set_xlim(x - pad, x + pad)
    ax.set_ylim(y - pad, y + pad)
    ax.set_aspect("equal")
    ax.set_title(
        f"{row['genero']} ({row['gbifID']}) · ±{r/1000:.1f} km",
        fontsize=9,
        color="#F3ECE4",
    )
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor("#7FA3C8")
        spine.set_linewidth(0.8)

fig.suptitle(
    "CG01 · Chiste geográfico: GBIF fuera de polígono vs. incertidumbre",
    fontsize=11,
    color="#F3ECE4",
)
plt.tight_layout()
out_path = Path(r"C:\Users\duran\Downloads\figura_CG01_chiste_geografico_gbif.png")
plt.savefig(out_path, dpi=300, facecolor=fig.get_facecolor())
print(f"Listo: {out_path}")
