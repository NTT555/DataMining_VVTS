import os
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from data_loader import ensure_output_dir, load_all_aircraft, load_metar


def plot_traffic_and_weather() -> tuple[str, str]:
    """Vẽ biểu đồ lưu lượng theo giờ, cơ cấu loại tàu bay, thời tiết METAR và phân bố tốc độ-độ cao."""
    out_dir = ensure_output_dir()
    df = load_all_aircraft()
    metar = load_metar()

    # 1. Tổng hợp lưu lượng + Đội bay + Thời tiết
    fig, axes = plt.subplots(3, 1, figsize=(13, 12), dpi=150)

    # Panel 1: Lưu lượng theo giờ
    ax0 = axes[0]
    df_t = df.dropna(subset=["recorded_dt"]).copy()
    df_t["hour_bucket"] = df_t["recorded_dt"].dt.floor("h")
    hourly = df_t.groupby("hour_bucket").agg(
        records=("hex", "count"),
        unique_aircraft=("hex", "nunique"),
    )
    ax0.bar(hourly.index, hourly["unique_aircraft"], width=0.03, color="#2980b9", label="Số tàu bay duy nhất (hex)")
    ax0_twin = ax0.twinx()
    ax0_twin.plot(hourly.index, hourly["records"], color="#e67e22", marker="o", linewidth=1.8, label="Tổng số bản ghi thu được")
    ax0.set_title("Lưu lượng tàu bay theo giờ quanh Tân Sơn Nhất (bán kính 40 NM)", fontweight="bold")
    ax0.set_ylabel("Số tàu bay duy nhất / giờ", color="#2980b9")
    ax0_twin.set_ylabel("Số bản ghi / giờ", color="#e67e22")
    ax0.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %Hh"))
    ax0.grid(True, linestyle="--", alpha=0.3)

    h1, l1 = ax0.get_legend_handles_labels()
    h2, l2 = ax0_twin.get_legend_handles_labels()
    ax0.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)

    # Panel 2: Top 12 loại tàu bay phổ biến
    ax1 = axes[1]
    top_types = df["t"].dropna().value_counts().head(12)
    if not top_types.empty:
        bars = ax1.barh(top_types.index[::-1], top_types.values[::-1], color="#16a085")
        ax1.bar_label(bars, padding=3, fontsize=8)
    ax1.set_title("Top loại tàu bay xuất hiện nhiều nhất (theo số bản ghi)", fontweight="bold")
    ax1.set_xlabel("Số bản ghi")
    ax1.grid(True, axis="x", linestyle="--", alpha=0.3)

    # Panel 3: Diễn biến thời tiết METAR (nhiệt độ, gió & đánh dấu mưa)
    ax2 = axes[2]
    if not metar.empty:
        m_plot = metar.dropna(subset=["obs_dt"]).copy()
        ax2.plot(m_plot["obs_dt"], m_plot["temp_num"], color="#c0392b", marker="o", lw=1.8, label="Nhiệt độ (°C)")
        ax2_twin = ax2.twinx()
        ax2_twin.plot(m_plot["obs_dt"], m_plot["wspd_num"], color="#27ae60", marker="^", linestyle="--", lw=1.5, label="Tốc độ gió (knots)")

        rain = m_plot[m_plot["wxString"].notna() & (m_plot["wxString"].astype(str).str.strip() != "")]
        if not rain.empty:
            ax2.scatter(rain["obs_dt"], rain["temp_num"], color="#3498db", s=90, zorder=5, label="Có mưa / thời tiết xấu (wxString)")
            for _, r in rain.iterrows():
                ax2.annotate(str(r["wxString"]), (r["obs_dt"], r["temp_num"]), textcoords="offset points", xytext=(0, 8), ha="center", fontsize=8, color="#1f618d", fontweight="bold")

        ax2.set_ylabel("Nhiệt độ (°C)", color="#c0392b")
        ax2_twin.set_ylabel("Tốc độ gió (knots)", color="#27ae60")
        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m %H:%M", tz=m_plot["obs_dt"].dt.tz))
        h1, l1 = ax2.get_legend_handles_labels()
        h2, l2 = ax2_twin.get_legend_handles_labels()
        ax2.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
    ax2.set_title("Diễn biến thời tiết quan trắc METAR tại VVTS", fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.3)

    fig.tight_layout()
    summary_path = os.path.join(out_dir, "traffic_weather_summary.png")
    fig.savefig(summary_path)
    plt.close(fig)

    # 2. Biểu đồ quan hệ Độ cao - Tốc độ (theo pha bay)
    fig2, ax = plt.subplots(figsize=(10, 6), dpi=150)
    valid = df.dropna(subset=["alt_num", "gs_num"]).copy()
    if not valid.empty:
        desc = valid[valid["baro_rate_num"] < -150]
        climb = valid[valid["baro_rate_num"] > 150]
        cruise = valid[(valid["baro_rate_num"].isna()) | (valid["baro_rate_num"].abs() <= 150)]
        ax.scatter(desc["gs_num"], desc["alt_num"], c="#e74c3c", s=16, alpha=0.65, label=f"Hạ độ cao ({len(desc)})")
        ax.scatter(climb["gs_num"], climb["alt_num"], c="#2ecc71", s=16, alpha=0.65, label=f"Lấy độ cao ({len(climb)})")
        ax.scatter(cruise["gs_num"], cruise["alt_num"], c="#7f8c8d", s=14, alpha=0.5, label=f"Bay bằng ({len(cruise)})")
    ax.set_title("Phân bố Độ cao vs Tốc độ mặt đất quanh Tân Sơn Nhất", fontweight="bold")
    ax.set_xlabel("Tốc độ mặt đất gs (knots)")
    ax.set_ylabel("Độ cao khí áp alt_baro (feet)")
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, linestyle="--", alpha=0.3)

    dist_path = os.path.join(out_dir, "altitude_speed_dist.png")
    fig2.tight_layout()
    fig2.savefig(dist_path)
    plt.close(fig2)

    return summary_path, dist_path


if __name__ == "__main__":
    s, d = plot_traffic_and_weather()
    print("Đã tạo:", s, "|", d)
