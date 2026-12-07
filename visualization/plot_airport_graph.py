import os
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from data_loader import ensure_output_dir, load_graph


def plot_airport_graph() -> str:
    """Vẽ sơ đồ mạng lưới đồ thị hạ tầng mặt đất sân bay Tân Sơn Nhất (OSM)."""
    out_dir = ensure_output_dir()
    nodes, edges = load_graph()

    fig, ax = plt.subplots(figsize=(13, 8), dpi=150)

    # Vẽ các cạnh theo loại aeroway
    edge_styles = {
        "taxiway": ("#7f8c8d", 1.2, 0.75, "Taxiway (867 cạnh)"),
        "taxilane": ("#9b59b6", 1.1, 0.8, "Taxilane (31 cạnh)"),
        "runway": ("#2c3e50", 4.0, 0.95, "Runway 07L/25R & 07R/25L (30 cạnh)"),
    }
    for aeroway, (color, lw, alpha, _) in edge_styles.items():
        sub = edges[edges["aeroway"] == aeroway]
        for _, row in sub.iterrows():
            ax.plot([row["u_lon"], row["v_lon"]], [row["u_lat"], row["v_lat"]], color=color, linewidth=lw, alpha=alpha, zorder=2)

    # Vẽ các nút trọng yếu
    role_styles = [
        ("junction", "#3498db", 16, "o", "Ngã rẽ đường lăn (junction)"),
        ("parking_position", "#2ecc71", 22, "s", "Vị trí đỗ (parking_position)"),
        ("gate", "#1abc9c", 28, "^", "Cửa khởi hành (gate)"),
        ("holding_position", "#f39c12", 42, "D", "Điểm chờ cất cánh (holding_position)"),
        ("runway_access_point", "#e74c3c", 48, "*", "Lối vào/ra đường băng (runway_access_point)"),
    ]
    for role, color, size, marker, label in role_styles:
        sub = nodes[nodes["node_role"] == role]
        if not sub.empty:
            ax.scatter(sub["lon"], sub["lat"], c=color, s=size, marker=marker, label=f"{label} ({len(sub)})", zorder=4, edgecolors="white", linewidths=0.4)

    handles, labels = ax.get_legend_handles_labels()
    for aeroway, (color, lw, _, label) in edge_styles.items():
        handles.append(Line2D([0], [0], color=color, lw=lw, label=label))

    ax.legend(handles=handles, loc="lower right", fontsize=8, frameon=True, facecolor="white", framealpha=0.92)
    ax.set_title("Đồ thị hạ tầng mặt đất Sân bay Tân Sơn Nhất (VVTS) — 957 nút, 928 cạnh", fontsize=13, fontweight="bold")
    ax.set_xlabel("Kinh độ (Longitude)")
    ax.set_ylabel("Vĩ độ (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.set_aspect("equal", adjustable="datalim")

    out_path = os.path.join(out_dir, "airport_graph.png")
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    print("Đã tạo:", plot_airport_graph())
