from plot_airport_graph import plot_airport_graph
from plot_airspace_trajectories import plot_airspace_trajectories
from plot_traffic_and_weather import plot_traffic_and_weather


def main() -> None:
    print("Đang cập nhật toàn bộ biểu đồ trực quan từ dữ liệu hiện có...")
    g_path = plot_airport_graph()
    print("  [1/4] Đồ thị sân bay:", g_path)

    traj_png, traj_html = plot_airspace_trajectories()
    print("  [2/4] Quỹ đạo không phận:", traj_png)
    print("  [3/4] Bản đồ tương tác:", traj_html)

    summary_png, dist_png = plot_traffic_and_weather()
    print("  [4/4] Lưu lượng & thời tiết:", summary_png, "|", dist_png)
    print("Hoàn tất! Kiểm tra kết quả trong thư mục visualization/output/")


if __name__ == "__main__":
    main()
