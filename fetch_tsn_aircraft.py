import logging
from logging.handlers import RotatingFileHandler
import os
import time
import requests
import pandas as pd
from datetime import datetime

# Tọa độ sân bay Tân Sơn Nhất (VVTS / SGN), bán kính 15 hải lý
LAT, LON, DIST = 10.8188, 106.6519, 15
ADSB_FI_URL = f"https://opendata.adsb.fi/api/v2/lat/{LAT}/lon/{LON}/dist/{DIST}"
ADSB_LOL_URL = f"https://api.adsb.lol/v2/lat/{LAT}/lon/{LON}/dist/{DIST}"
METAR_URL = "https://aviationweather.gov/api/data/metar?ids=VVTS&format=json"

# Lịch quét tối ưu cho ST-GNN:
# - Ban ngày (05:30 - 23:30): adsb.fi mỗi 30s (không lo giới hạn 500 req/ngày)
# - Ban đêm (23:30 - 05:30): mỗi 180s (tiết kiệm băng thông/dung lượng)
# - adsb.lol bổ sung mỗi 300s (288 req/ngày < 500 req/ngày) để tăng độ phủ tàu bay mặt đất
DAY_INTERVAL_SECONDS = 30
NIGHT_INTERVAL_SECONDS = 180
ADSB_LOL_INTERVAL_SECONDS = 300
METAR_INTERVAL_SECONDS = 900  # 15 phút/lần

DATA_DIR = "data"
LOG_DIR = "logs"
LOG_FILE = os.path.join(LOG_DIR, "collector.log")
WEATHER_CSV = os.path.join(DATA_DIR, "tsn_weather_metar.csv")

ADSB_COLUMNS = [
    "recorded_at",
    "source",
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


def setup_logger() -> logging.Logger:
    """Khởi tạo logger ghi song song ra console và file logs/collector.log."""
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger("tsn_collector")
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


logger = setup_logger()


def get_current_interval(now: datetime) -> int:
    """Trả về chu kỳ quét ADS-B (giây) theo khung giờ cao điểm/thấp điểm."""
    hm = now.hour * 60 + now.minute
    if 5 * 60 + 30 <= hm < 23 * 60 + 30:
        return DAY_INTERVAL_SECONDS
    return NIGHT_INTERVAL_SECONDS


def append_csv(df: pd.DataFrame, path: str) -> None:
    """Ghi nối tiếp DataFrame vào file CSV, tự động tạo thư mục và header nếu cần."""
    if df.empty:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    file_exists = os.path.exists(path)
    try:
        df.to_csv(path, mode="a", header=not file_exists, index=False, encoding="utf-8-sig")
    except PermissionError as e:
        logger.error("Không thể ghi vào %s (có thể file đang bị Excel khóa): %s", path, e)
    except Exception:
        logger.exception("Lỗi không xác định khi ghi file %s", path)


def load_last_obs_time(path: str) -> str | None:
    """Đọc obsTime cuối cùng từ file METAR CSV khi khởi động để tránh ghi trùng."""
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_csv(path, usecols=["obsTime"])
        if not df.empty:
            val = df["obsTime"].dropna().iloc[-1]
            return str(val)
    except Exception as e:
        logger.warning("Không đọc được obsTime cũ từ %s: %s", path, e)
    return None


last_obs_time: str | None = load_last_obs_time(WEATHER_CSV)
lol_cooldown_until: float = 0.0


def fetch_metar(now: datetime) -> None:
    """Lấy bản tin thời tiết METAR mới nhất của VVTS, chỉ ghi khi có obsTime mới."""
    global last_obs_time
    resp = requests.get(METAR_URL, timeout=15)
    if resp.status_code != 200:
        logger.warning("METAR API trả về mã lỗi HTTP %s", resp.status_code)
        return
    data = resp.json()
    if not data:
        logger.warning("METAR API trả về dữ liệu rỗng cho VVTS.")
        return
    m = data[0]
    obs_time = m.get("reportTime")
    if obs_time == last_obs_time:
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
    logger.info("METAR VVTS mới (obsTime=%s): %s", obs_time, row["rawOb"])


def query_adsb_source(url: str, source_name: str, now: datetime) -> tuple[list[dict], int]:
    """Gọi 1 nguồn ADS-B và gắn nhãn nguồn. Trả về (danh sách tàu bay, status_code)."""
    global lol_cooldown_until
    headers = {"User-Agent": "TSN-STGNN-Research/1.0"}
    resp = requests.get(url, headers=headers, timeout=20)
    if resp.status_code == 429:
        retry_after = int(resp.headers.get("Retry-After", 300))
        if source_name == "adsb.lol":
            lol_cooldown_until = time.time() + retry_after
        logger.warning("%s bị giới hạn HTTP 429, tạm nghỉ %ss.", source_name, retry_after)
        return [], 429
    if resp.status_code != 200:
        logger.warning("%s trả về lỗi HTTP %s", source_name, resp.status_code)
        return [], resp.status_code

    ac = resp.json().get("ac", [])
    for item in ac:
        item["source"] = source_name
    return ac, 200


def fetch_adsb(now: datetime, include_lol: bool = False) -> None:
    """Lấy dữ liệu tàu bay ADS-B từ adsb.fi (và tùy chọn bổ sung adsb.lol), gộp trùng theo hex."""
    records_by_hex: dict[str, dict] = {}
    fi_count = 0
    lol_count = 0
    fi_ok = False
    lol_ok = False

    try:
        ac_fi, status_fi = query_adsb_source(ADSB_FI_URL, "adsb.fi", now)
        if status_fi == 200:
            fi_ok = True
            fi_count = len(ac_fi)
            for item in ac_fi:
                h = item.get("hex")
                if h:
                    records_by_hex[h] = item
    except Exception as e:
        logger.warning("Lỗi kết nối adsb.fi: %s", e)

    if include_lol and time.time() >= lol_cooldown_until:
        try:
            ac_lol, status_lol = query_adsb_source(ADSB_LOL_URL, "adsb.lol", now)
            if status_lol == 200:
                lol_ok = True
                lol_count = len(ac_lol)
                for item in ac_lol:
                    h = item.get("hex")
                    if not h:
                        continue
                    if h not in records_by_hex:
                        records_by_hex[h] = item
                    else:
                        # Giữ bản ghi có tín hiệu vị trí mới hơn (seen_pos nhỏ hơn)
                        old_seen = records_by_hex[h].get("seen_pos", 9999)
                        new_seen = item.get("seen_pos", 9999)
                        if new_seen < old_seen:
                            records_by_hex[h] = item
        except Exception as e:
            logger.warning("Lỗi kết nối adsb.lol: %s", e)

    if not fi_ok and (not include_lol or not lol_ok):
        logger.error("Cả hai nguồn ADS-B đều không phản hồi hợp lệ trong chu kỳ này.")
        return

    if not records_by_hex:
        if 6 <= now.hour < 22:
            logger.warning("Bất thường ban ngày: 0 tàu bay trong vùng quét (adsb.fi=%d, adsb.lol=%d).", fi_count, lol_count)
        else:
            logger.info("Không có tàu bay nào trong vùng quét (adsb.fi=%d, adsb.lol=%d).", fi_count, lol_count)
        return

    df = pd.DataFrame(list(records_by_hex.values()))
    df["recorded_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    if "flight" in df.columns:
        df["flight"] = df["flight"].apply(lambda x: x.strip() if isinstance(x, str) else x)
    df = df.reindex(columns=ADSB_COLUMNS)

    missing_coords = int(df["lat"].isna().sum() + df["lon"].isna().sum())
    if missing_coords > 0:
        logger.warning("Phát hiện %d giá trị lat/lon bị thiếu trong %d bản ghi.", missing_coords, len(df))

    df_ground = df[df["alt_baro"] == "ground"]

    date_str = now.strftime("%Y-%m-%d")
    all_csv = os.path.join(DATA_DIR, f"tsn_all_aircraft_{date_str}.csv")
    ground_csv = os.path.join(DATA_DIR, f"tsn_ground_aircraft_{date_str}.csv")

    append_csv(df, all_csv)
    append_csv(df_ground, ground_csv)
    logger.info(
        "ADS-B: tổng=%d | mặt đất=%d (adsb.fi=%d, adsb.lol=%d) -> %s",
        len(df),
        len(df_ground),
        fi_count,
        lol_count if include_lol else -1,
        all_csv,
    )


if __name__ == "__main__":
    logger.info(
        "Khởi động thu thập TSN | Ngày=%ss, Đêm=%ss | adsb.lol=%ss | METAR=%sp | Log=%s",
        DAY_INTERVAL_SECONDS,
        NIGHT_INTERVAL_SECONDS,
        ADSB_LOL_INTERVAL_SECONDS,
        METAR_INTERVAL_SECONDS // 60,
        LOG_FILE,
    )
    last_metar_time = 0.0
    last_lol_time = 0.0
    try:
        while True:
            cycle_start = time.monotonic()
            now = datetime.now()
            now_ts = time.time()

            if now_ts - last_metar_time >= METAR_INTERVAL_SECONDS:
                try:
                    fetch_metar(now)
                    last_metar_time = now_ts
                except Exception as e:
                    logger.warning("Lỗi kết nối METAR: %s", e)

            use_lol = (now_ts - last_lol_time) >= ADSB_LOL_INTERVAL_SECONDS
            if use_lol:
                last_lol_time = now_ts

            try:
                fetch_adsb(now, include_lol=use_lol)
            except Exception:
                logger.exception("Lỗi bất thường trong chu kỳ fetch_adsb")

            interval = get_current_interval(now)
            elapsed = time.monotonic() - cycle_start
            if elapsed > interval:
                logger.warning("Chu kỳ xử lý mất %.1fs (vượt ngưỡng %ss).", elapsed, interval)
            time.sleep(max(0.0, interval - elapsed))
    except KeyboardInterrupt:
        logger.info("Người dùng đã dừng quét (Ctrl+C).")
