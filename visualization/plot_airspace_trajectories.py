import os
import matplotlib.pyplot as plt
import numpy as np
import plotly.express as px
from data_loader import TSN_LAT, TSN_LON, ensure_output_dir, load_all_aircraft, load_graph


def plot_airspace_trajectories() -> tuple[str, str]:
    """Vẽ bản đồ quỹ đạo tàu bay quanh Tân Sơn Nhất (PNG tĩnh + HTML tương tác)."""
    out_dir = ensure_output_dir()
    df = load_all_aircraft()
    _, edges = load_graph()

    df_valid = df.dropna(subset=["lat_num", "lon_num"]).copy()
    if df_valid.empty:
        raise ValueError("Chưa có bản ghi tọa độ hợp lệ để vẽ quỹ đạo.")

    runways = edges[edges["aeroway"] == "runway"]

    # 1. Biểu đồ PNG 2 khung: Toàn vùng 40 NM & Phóng to vùng lõi 10 NM
    fig, axes = plt.subplots(1, 2, figsize=(15, 7), dpi=150)

    # Khung trái: Toàn vùng 40 NM tô màu theo độ cao
    ax0 = axes[0]
    alt_vals = df_valid["alt_num"].fillna(0)
    sc0 = ax0.scatter(
        df_valid["lon_num"],
        df_valid["lat_num"],
        c=alt_vals,
        cmap="viridis",
        s=14,
        alpha=0.75,
        vmin=0,
        vmax=min(float(alt_vals.quantile(0.95)), 35000) if len(alt_vals) else 35000,
    )
    for _, r in runways.iterrows():
        ax0.plot([r["u_lon"], r["v_lon"]], [r["u_lat"], r["v_lat"]], color="red", lw=2.5, zorder=5)
    ax0.scatter([TSN_LON], [TSN_LAT], color="red", marker="+", s=120, zorder=6, label="Tâm VVTS")

    # Vẽ vòng tròn tham chiếu 15 NM và 40 NM (~1 độ lat ≈ 60 NM)
    theta = np.linspace(0, 2 * np.pi, 200)
    for r_nm, ls in [(15, "--"), (40, ":")]:
        dlat = r_nm / 60.0
        dlon = dlat / np.cos(np.radians(TSN_LAT))
        ax0.plot(TSN_LON + dlon * np.cos(theta), TSN_LAT + dlat * np.sin(theta), linestyle=ls, color="gray", lw=1, label=f"Vành đai {r_nm} NM")

    cbar = fig.colorbar(sc0, ax=ax0, fraction=0.046, pad=0.04)
    cbar.set_label("Độ cao khí áp alt_baro (feet)")
    ax0.set_title(f"Phân bố quỹ đạo bán kính 40 NM ({len(df_valid)} điểm / {df_valid['hex'].nunique()} tàu bay)")
    ax0.set_xlabel("Kinh độ (Longitude)")
    ax0.set_ylabel("Vĩ độ (Latitude)")
    ax0.legend(loc="lower right", fontsize=8)
    ax0.grid(True, linestyle="--", alpha=0.3)
    ax0.set_aspect("equal", adjustable="box")

    # Khung phải: Phóng to vùng lõi ~12 NM quanh 2 đường băng tô màu theo pha lên/xuống
    ax1 = axes[1]
    near = df_valid[df_valid["dst_num"] <= 15].copy()
    descending = near[near["baro_rate_num"] < -150]
    climbing = near[near["baro_rate_num"] > 150]
    level = near[(near["baro_rate_num"].isna()) | (near["baro_rate_num"].abs() <= 150)]

    if not descending.empty:
        ax1.scatter(descending["lon_num"], descending["lat_num"], c="#e74c3c", s=22, alpha=0.8, label=f"Hạ độ cao / Tiếp cận ({len(descending)})")
    if not climbing.empty:
        ax1.scatter(climbing["lon_num"], climbing["lat_num"], c="#2ecc71", s=22, alpha=0.8, label=f"Lấy độ cao / Cất cánh ({len(climbing)})")
    if not level.empty:
        ax1.scatter(level["lon_num"], level["lat_num"], c="#95a5a6", s=16, alpha=0.6, label=f"Bay bằng / Khác ({len(level)})")

    for _, r in runways.iterrows():
        ax1.plot([r["u_lon"], r["v_lon"]], [r["u_lat"], r["v_lat"]], color="black", lw=3, zorder=6)

    ax1.set_xlim(TSN_LON - 0.25, TSN_LON + 0.25)
    ax1.set_ylim(TSN_LAT - 0.22, TSN_LAT + 0.22)
    ax1.set_title("Phóng to vùng tiếp cận gần (≤ 15 NM) & 2 đường băng")
    ax1.set_xlabel("Kinh độ (Longitude)")
    ax1.set_ylabel("Vĩ độ (Latitude)")
    ax1.legend(loc="lower right", fontsize=8)
    ax1.grid(True, linestyle="--", alpha=0.3)
    ax1.set_aspect("equal", adjustable="box")

    t_min = df_valid["recorded_dt"].min()
    t_max = df_valid["recorded_dt"].max()
    fig.suptitle(f"Quỹ đạo ADS-B khu vực Tân Sơn Nhất ({t_min:%d/%m %H:%M} → {t_max:%d/%m %H:%M})", fontsize=13, fontweight="bold")
    fig.tight_layout()

    png_path = os.path.join(out_dir, "airspace_trajectories.png")
    fig.savefig(png_path)
    plt.close(fig)

    # 2. Bản đồ HTML tương tác (Plotly)
    df_valid["alt_display"] = df_valid["alt_num"].fillna(0)
    fig_html = px.scatter_mapbox(
        df_valid,
        lat="lat_num",
        lon="lon_num",
        color="alt_display",
        color_continuous_scale="Viridis",
        hover_name="flight",
        hover_data=["hex", "t", "alt_baro", "gs", "baro_rate", "dst", "recorded_at"],
        zoom=9,
        center={"lat": TSN_LAT, "lon": TSN_LON},
        mapbox_style="open-street-map",
        title=f"Bản đồ tương tác ADS-B quanh Tân Sơn Nhất ({len(df_valid)} bản ghi)",
    )
    fig_html.update_layout(margin={"r": 0, "t": 45, "l": 0, "b": 0})
    html_path = os.path.join(out_dir, "airspace_interactive.html")
    fig_html.write_html(html_path)

    return png_path, html_path


if __name__ == "__main__":
    p, h = plot_airspace_trajectories()
    print("Đã tạo:", p, "|", h)
