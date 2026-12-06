import os
import time
import requests
import pandas as pd
from datetime import datetime

# Tọa độ sân bay Tân Sơn Nhất (VVTS / SGN), bán kính 15 hải lý
LAT, LON, DIST = 10.8188, 106.6519, 15
URL = f"https://api.adsb.lol/v2/lat/{LAT}/lon/{LON}/dist/{DIST}"
METAR_URL = "https://aviationweather.gov/api/data/metar?ids=VVTS&format=json"
INTERVAL_SECONDS = 30
METAR_INTERVAL_SECONDS = 900  # 15 phút/lần cho bản tin METAR (bắt kịp cả SPECI)

ALL_CSV = "tsn_all_aircraft.csv"
GROUND_CSV = "tsn_ground_aircraft.csv"
WEATHER_CSV = "tsn_weather_metar.csv"

ADSB_COLUMNS = [
    "recorded_at",
    "hex",
    "flight",
    "r",
    "t",
    "lat",
    "lon",
    "alt_baro",
    "alt_geom",
    "gs",
    "ias",
    "tas",
    "track",
    "mag_heading",
    "true_heading",
    "baro_rate",
    "geom_rate",
    "squawk",
    "category",
    "nav_qnh",
    "nav_altitude_mcp",
    "seen_pos",
    "seen",
    "rssi",
    "dst",
    "dir",
]


def append_csv(df: pd.DataFrame, path: str) -> None:
    """Ghi nối tiếp DataFrame vào file CSV, tự động thêm header nếu file chưa tồn tại."""
    if df.empty:
        return
    file_exists = os.path.exists(path)
    df.to_csv(path, mode="a", header=not file_exists, index=False, encoding="utf-8-sig")


last_obs_time: str | None = None


def fetch_metar(now: datetime) -> None:
    """Lấy bản tin thời tiết METAR mới nhất của sân bay Tân Sơn Nhất (VVTS), chỉ ghi khi có obsTime mới."""
    global last_obs_time
    resp = requests.get(METAR_URL, timeout=15)
    if resp.status_code != 200:
        print(f"[{now.strftime('%H:%M:%S')}] Lỗi METAR API: {resp.status_code}")
        return
    data = resp.json()
    if not data:
        return
    m = data[0]
    obs_time = m.get("reportTime")
    if obs_time == last_obs_time:
        print(f"[{now.strftime('%H:%M:%S')}] METAR VVTS chưa có bản tin mới (obsTime={obs_time}).")
        return

    last_obs_time = obs_time
    row = {
        "recorded_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "icaoId": m.get("icaoId"),
        "obsTime": obs_time,
        "temp": m.get("temp"),
        "dewp": m.get("dewp"),
        "wdir": m.get("wdir"),
        "wspd": m.get("wspd"),
        "wgst": m.get("wgst"),
        "visib": m.get("visib"),
        "altim": m.get("altim"),
        "wxString": m.get("wxString"),
        "rawOb": m.get("rawOb"),
    }
    append_csv(pd.DataFrame([row]), WEATHER_CSV)
    print(f"[{now.strftime('%H:%M:%S')}] METAR VVTS: {row['rawOb']}")


def fetch_adsb(now: datetime) -> None:
    """Lấy dữ liệu tàu bay ADS-B quanh sân bay Tân Sơn Nhất."""
    response = requests.get(URL, timeout=30)
    if response.status_code != 200:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Lỗi API: {response.status_code}")
        return

    ac = response.json().get("ac", [])
    if not ac:
        print(f"[{now.strftime('%H:%M:%S')}] Không có tàu bay nào trong vùng quét.")
        return

    df = pd.DataFrame(ac)
    df["recorded_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    if "flight" in df.columns:
        df["flight"] = df["flight"].apply(lambda x: x.strip() if isinstance(x, str) else x)
    df = df.reindex(columns=ADSB_COLUMNS)

    df_ground = df[df["alt_baro"] == "ground"]

    print(f"[{now.strftime('%H:%M:%S')}] Tổng: {len(df)} | Mặt đất: {len(df_ground)}")
    append_csv(df, ALL_CSV)
    append_csv(df_ground, GROUND_CSV)


if __name__ == "__main__":
    print(f"Bắt đầu quét ADS-B mỗi {INTERVAL_SECONDS}s và METAR mỗi {METAR_INTERVAL_SECONDS // 60} phút (nhấn Ctrl+C để dừng)...")
    last_metar_time = 0.0
    try:
        while True:
            now = datetime.now()
            now_ts = time.time()
            if now_ts - last_metar_time >= METAR_INTERVAL_SECONDS:
                try:
                    fetch_metar(now)
                    last_metar_time = now_ts
                except Exception as e:
                    print(f"[{now.strftime('%H:%M:%S')}] Lỗi kết nối METAR: {e}")

            try:
                fetch_adsb(now)
            except Exception as e:
                print(f"[{now.strftime('%H:%M:%S')}] Lỗi kết nối ADS-B: {e}")

            time.sleep(INTERVAL_SECONDS)
    except KeyboardInterrupt:
        print("\nĐã dừng quét.")
