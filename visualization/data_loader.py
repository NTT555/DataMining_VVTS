import glob
import os
import pandas as pd


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT_DIR, "data")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

TSN_LAT = 10.8188
TSN_LON = 106.6519


def ensure_output_dir() -> str:
    """Tạo thư mục visualization/output nếu chưa tồn tại."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    return OUTPUT_DIR


def load_all_aircraft() -> pd.DataFrame:
    """Đọc và gộp toàn bộ các file tsn_all_aircraft_*.csv trong thư mục data/."""
    pattern = os.path.join(DATA_DIR, "tsn_all_aircraft_*.csv")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"Không tìm thấy file dữ liệu nào khớp: {pattern}")

    frames = []
    for f in files:
        df = pd.read_csv(f, low_memory=False)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()

    df_all = pd.concat(frames, ignore_index=True)
    df_all["recorded_dt"] = pd.to_datetime(df_all["recorded_at"], errors="coerce")
    df_all["alt_num"] = pd.to_numeric(df_all["alt_baro"], errors="coerce")
    df_all["gs_num"] = pd.to_numeric(df_all["gs"], errors="coerce")
    df_all["baro_rate_num"] = pd.to_numeric(df_all["baro_rate"], errors="coerce")
    df_all["lat_num"] = pd.to_numeric(df_all["lat"], errors="coerce")
    df_all["lon_num"] = pd.to_numeric(df_all["lon"], errors="coerce")
    df_all["dst_num"] = pd.to_numeric(df_all["dst"], errors="coerce")
    return df_all


def load_metar() -> pd.DataFrame:
    """Đọc dữ liệu thời tiết METAR từ data/tsn_weather_metar.csv."""
    path = os.path.join(DATA_DIR, "tsn_weather_metar.csv")
    if not os.path.exists(path):
        return pd.DataFrame()
    df = pd.read_csv(path)
    df["obs_dt"] = pd.to_datetime(df["obsTime"], errors="coerce", utc=True).dt.tz_convert("Asia/Ho_Chi_Minh")
    df["recorded_dt"] = pd.to_datetime(df["recorded_at"], errors="coerce")
    df["temp_num"] = pd.to_numeric(df["temp"], errors="coerce")
    df["wspd_num"] = pd.to_numeric(df["wspd"], errors="coerce")
    return df.drop_duplicates(subset=["obsTime"]).sort_values("obs_dt")


def load_graph() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Đọc dữ liệu đồ thị sân bay tsn_graph_nodes.csv và tsn_graph_edges.csv."""
    nodes = pd.read_csv(os.path.join(ROOT_DIR, "tsn_graph_nodes.csv"))
    edges = pd.read_csv(os.path.join(ROOT_DIR, "tsn_graph_edges.csv"))
    return nodes, edges
