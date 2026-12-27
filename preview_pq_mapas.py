from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyproj import Transformer

NAVY_FIG, NAVY_AX = "#0B1F3A", "#102B4E"
to_m = Transformer.from_crs("EPSG:4326", "EPSG:6372", always_xy=True).transform

def plot_hexbin_pair(df_q, df_p, out_png, title, dpi=150):
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    fig.patch.set_facecolor(NAVY_FIG)

    for ax, df, label in zip(axes, (df_q, df_p), ("Quercus", "Pinus")):
        ax.set_facecolor(NAVY_AX)
        x, y = to_m(df["lon"].to_numpy(), df["lat"].to_numpy())
        hb = ax.hexbin(x, y, gridsize=85, bins="log", cmap="YlOrBr", mincnt=1)
        ax.set_title(f"{label} (n={len(df):,})", color="#F3ECE4", fontsize=10)
        ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([])
        for s in ax.spines.values():
            s.set_edgecolor("#7FA3C8"); s.set_linewidth(0.8)
        cb = fig.colorbar(hb, ax=ax, fraction=0.04, pad=0.02)
        cb.ax.yaxis.set_tick_params(color="#F3ECE4")
        plt.setp(cb.ax.get_yticklabels(), color="#F3ECE4", fontsize=8)

    fig.suptitle(title, color="#F3ECE4", fontsize=12)
    plt.tight_layout()
    plt.savefig(out_png, dpi=dpi, facecolor=fig.get_facecolor())
    plt.close(fig)

# Ejemplo de uso (ajusta rutas/columnas a tu parquet/csv auditado):
# snib = pd.read_parquet("snib_pq_intersectado.parquet", columns=["lon", "lat", "genero"])
# plot_hexbin_pair(
#     snib[snib["genero"] == "Quercus"],
#     snib[snib["genero"] == "Pinus"],
#     Path(r"C:\Users\duran\Downloads\preview_A_hexbin_snib.png"),
#     "Vista previa A · Densidad hexbin SNIB-CONABIO",
#     dpi=120,
# )
