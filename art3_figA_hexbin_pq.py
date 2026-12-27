from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
import numpy as np
import pandas as pd
from pyproj import CRS, Transformer
import shapefile
from shapely.geometry import box, shape
from shapely.ops import transform as shp_transform

DATA_PATH = Path(r"C:\Users\duran\Downloads\snib_pq_en_ecort08gw_v1.csv")
SHP_PATH = Path(r"C:\Users\duran\Downloads\capas_base\geo\ecort08cw.shp")
OUT_PNG = Path(r"C:\Users\duran\Downloads\preview_A_hexbin_pq.png")

NAVY_FIG, NAVY_AX = "#0B1F3A", "#102B4E"
TARGET_CRS = CRS.from_epsg(6372)

df = pd.read_csv(DATA_PATH, usecols=["longitud", "latitud", "genero"], low_memory=False)
df = df.dropna(subset=["longitud", "latitud", "genero"])
df = df[
    df["longitud"].between(-119.0, -86.0)
    & df["latitud"].between(14.0, 33.5)
]

to_m = Transformer.from_crs("EPSG:4326", TARGET_CRS, always_xy=True).transform
x_all, y_all = to_m(df["longitud"].to_numpy(), df["latitud"].to_numpy())
df["x_m"] = x_all
df["y_m"] = y_all

prj_path = SHP_PATH.with_suffix(".prj")
shp_crs = CRS.from_wkt(prj_path.read_text(encoding="utf-8", errors="ignore")) if prj_path.exists() else CRS.from_epsg(4326)
shp_to_m = Transformer.from_crs(shp_crs, TARGET_CRS, always_xy=True).transform

sf = shapefile.Reader(str(SHP_PATH), encoding="latin1", encodingErrors="replace")
polys_m = []
for shp in sf.iterShapes():
    g = shape(shp.__geo_interface__)
    if not g.is_valid:
        g = g.buffer(0)
    polys_m.append(shp_transform(shp_to_m, g))

xmin, xmax = np.percentile(df["x_m"], 0.1) - 80000, np.percentile(df["x_m"], 99.9) + 80000
ymin, ymax = np.percentile(df["y_m"], 0.1) - 80000, np.percentile(df["y_m"], 99.9) + 80000
ventana = box(xmin, ymin, xmax, ymax)

# Recortar polígonos una sola vez para ambos paneles
land_rings = []
for poly in polys_m:
    inter = poly.intersection(ventana)
    if inter.is_empty:
        continue
    geoms = list(inter.geoms) if hasattr(inter, "geoms") else [inter]
    for geom in geoms:
        if geom.geom_type == "Polygon" and not geom.exterior.is_empty:
            land_rings.append(list(geom.exterior.coords))

fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.6))
fig.patch.set_facecolor(NAVY_FIG)

for ax, genero in zip(axes, ("Quercus", "Pinus")):
    sub = df[df["genero"] == genero]
    ax.set_facecolor(NAVY_AX)

    for coords in land_rings:
        ax.add_patch(
            MplPolygon(
                coords,
                closed=True,
                facecolor="#1B3A5E",
                edgecolor="#7FA3C8",
                linewidth=0.55,
                zorder=1,
            )
        )

    hb = ax.hexbin(
        sub["x_m"].to_numpy(),
        sub["y_m"].to_numpy(),
        gridsize=85,
        extent=(xmin, xmax, ymin, ymax),
        bins="log",
        cmap="YlOrBr",
        mincnt=1,
        linewidths=0.1,
        zorder=3,
    )

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")
    ax.set_title(f"{genero} · n = {len(sub):,}", color="#F3ECE4", fontsize=10.5)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_edgecolor("#7FA3C8"); s.set_linewidth(0.8)

    cb = fig.colorbar(hb, ax=ax, fraction=0.04, pad=0.02)
    cb.set_label("log10(registros)", color="#F3ECE4", fontsize=8.5)
    cb.ax.yaxis.set_tick_params(color="#F3ECE4")
    plt.setp(cb.ax.get_yticklabels(), color="#F3ECE4", fontsize=8)

fig.suptitle("Vista previa A · Densidad espacial hexbin por género (SNIB-CONABIO)", color="#F3ECE4", fontsize=12)
plt.tight_layout()
plt.savefig(OUT_PNG, dpi=150, facecolor=fig.get_facecolor())
plt.close(fig)
print(f"Listo: {OUT_PNG}")
