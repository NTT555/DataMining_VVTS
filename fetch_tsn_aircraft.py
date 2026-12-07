import argparse
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import time
import requests
import pandas as pd
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def now_vn() -> datetime:
    """Trả về thời gian hiện tại theo múi giờ Việt Nam (UTC+7) dù chạy trên Windows hay server UTC."""
    return datetime.now(VN_TZ).replace(tzinfo=None)

# Tọa độ sân bay Tân Sơn Nhất (VVTS / SGN), bán kính 40 hải lý (bắt cả tàu bay tiếp cận từ xa 5-15 phút)
LAT, LON, DIST = 10.8188, 106.6519, 40
ADSB_LOL_URL = f"https://api.adsb.lol/v2/lat/{LAT}/lon/{LON}/dist/{DIST}"
METAR_URL = "https://aviationweather.gov/api/data/metar?ids=VVTS&format=json"
TAF_URL = "https://aviationweather.gov/api/data/taf?ids=VVTS&format=json"
NEARBY_METAR_URL = (
    "https://aviationweather.gov/api/data/metar"
    "?ids=VVTS,VVCT,VVPQ,VVCR,VVDL,VVDN,VVNB&format=json"
)
SIGMET_URL = "https://aviationweather.gov/api/data/isigmet?format=json"

# 5 điểm quan trắc Open-Meteo: tâm TSN + 4 cửa ngõ vành đai ~25 NM
OPEN_METEO_POINTS = [
    ("CENTER_VVTS", 10.8188, 106.6519),
    ("NE_25NM", 10.9850, 107.0350),  # Hành lang tiếp cận chính 25L/25R (Đông Bắc)
    ("SW_25NM", 10.6520, 106.2690),  # Hành lang đầu 07L/07R (Tây Nam)
    ("NW_25NM", 11.1200, 106.3500),  # Hành lang cất cánh rẽ Bắc - Tây Bắc
    ("SE_25NM", 10.5200, 106.9500),  # Hành lang Đông Nam
]
OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast?"
    f"latitude={','.join(str(p[1]) for p in OPEN_METEO_POINTS)}"
    f"&longitude={','.join(str(p[2]) for p in OPEN_METEO_POINTS)}"
    "&current=temperature_2m,precipitation,rain,cloud_cover,wind_speed_10m,wind_direction_10m,wind_gusts_10m"
    "&hourly=cape,wind_speed_850hPa,wind_direction_850hPa,precipitation_probability"
    "&forecast_days=1&timezone=Asia/Ho_Chi_Minh"
)
SIGMET_WATCH_FIRS = {"VVHM", "VVHN", "VDPP", "WSSS", "WSJC"}
REQUEST_HEADERS = {"User-Agent": "TSN-STGNN-Research/1.0"}

# Tùy chọn nhập Free API Key của adsb.lol qua biến môi trường ADSB_LOL_API_KEY
# - Không có key (500 req/ngày): Ngày 150s (~420 req) + Đêm 360s (~65 req) = ~485 req/ngày
# - Có Free API Key (1.000 req/ngày): Ngày 75s (~840 req) + Đêm 180s (~130 req) = ~970 req/ngày
ADSB_LOL_API_KEY = os.getenv("ADSB_LOL_API_KEY", "").strip()

if ADSB_LOL_API_KEY:
    DAY_INTERVAL_SECONDS = 75
    NIGHT_INTERVAL_SECONDS = 180
else:
    DAY_INTERVAL_SECONDS = 150
    NIGHT_INTERVAL_SECONDS = 360

METAR_INTERVAL_SECONDS = 900          # 15 phút/lần
TAF_INTERVAL_SECONDS = 3600           # 60 phút/lần (dự báo thời tiết sân bay)
OPEN_METEO_INTERVAL_SECONDS = 900     # 15 phút/lần (Open-Meteo cập nhật current 15 phút)
NEARBY_METAR_INTERVAL_SECONDS = 900   # 15 phút/lần (METAR 7 sân bay Việt Nam)
SIGMET_INTERVAL_SECONDS = 900         # 15 phút/lần (cảnh báo giông/nhiễu động FIR)

DATA_DIR = "data"
LOG_DIR = "logs"
LOG_FILE = os.path.join(LOG_DIR, "collector.log")
WEATHER_CSV = os.path.join(DATA_DIR, "tsn_weather_metar.csv")
TAF_CSV = os.path.join(DATA_DIR, "tsn_weather_taf.csv")
OPEN_METEO_CSV = os.path.join(DATA_DIR, "tsn_weather_openmeteo_ring.csv")
NEARBY_METAR_CSV = os.path.join(DATA_DIR, "vn_nearby_metar.csv")
SIGMET_CSV = os.path.join(DATA_DIR, "vvhm_sigmet.csv")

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
    """Trả về chu kỳ quét ADS-B (giây) theo khung giờ cao điểm (05:30-23:00) / thấp điểm."""
    hm = now.hour * 60 + now.minute
    if 5 * 60 + 30 <= hm < 23 * 60:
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


def load_last_time_col(path: str, col: str) -> str | None:
    """Đọc mốc thời gian cuối cùng từ file CSV khi khởi động để tránh ghi trùng."""
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_csv(path, usecols=[col])
        if not df.empty:
            val = df[col].dropna().iloc[-1]
            return str(val)
    except Exception as e:
        logger.warning("Không đọc được %s cũ từ %s: %s", col, path, e)
    return None


def load_seen_keys(path: str, cols: list[str]) -> set[tuple[str, ...]]:
    """Đọc tập khóa đã lưu từ CSV khi khởi động để chống ghi trùng dữ liệu đa điểm/đa sự kiện."""
    if not os.path.exists(path):
        return set()
    try:
        df = pd.read_csv(path, usecols=cols, dtype=str)
        if df.empty:
            return set()
        return set(df.fillna("").itertuples(index=False, name=None))
    except Exception as e:
        logger.warning("Không đọc được khóa chống trùng từ %s: %s", path, e)
        return set()


def load_last_station_times(path: str, station_col: str, time_col: str) -> dict[str, str]:
    """Đọc mốc thời gian mới nhất theo từng mã trạm khi khởi động."""
    if not os.path.exists(path):
        return {}
    try:
        df = pd.read_csv(path, usecols=[station_col, time_col], dtype=str).dropna()
        if df.empty:
            return {}
        return dict(zip(df[station_col], df[time_col]))
    except Exception as e:
        logger.warning("Không đọc được lịch sử trạm từ %s: %s", path, e)
        return {}


last_obs_time: str | None = load_last_time_col(WEATHER_CSV, "obsTime")
last_taf_issue_time: str | None = load_last_time_col(TAF_CSV, "issueTime")
seen_openmeteo_keys: set[tuple[str, str]] = load_seen_keys(OPEN_METEO_CSV, ["point_id", "obsTime"])
last_nearby_metar_times: dict[str, str] = load_last_station_times(NEARBY_METAR_CSV, "icaoId", "reportTime")
seen_sigmet_keys: set[tuple[str, ...]] = load_seen_keys(
    SIGMET_CSV, ["firId", "seriesId", "validTimeFrom", "hazard"]
)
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


def fetch_taf(now: datetime) -> None:
    """Lấy bản tin dự báo thời tiết sân bay TAF mới nhất của VVTS, chỉ ghi khi có issueTime mới."""
    global last_taf_issue_time
    resp = requests.get(TAF_URL, timeout=15)
    if resp.status_code != 200:
        logger.warning("TAF API trả về mã lỗi HTTP %s", resp.status_code)
        return
    data = resp.json()
    if not data:
        logger.warning("TAF API trả về dữ liệu rỗng cho VVTS.")
        return
    t = data[0]
    issue_time = t.get("issueTime")
    if issue_time == last_taf_issue_time:
        return

    last_taf_issue_time = issue_time
    row = {
        "recorded_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "icaoId": t.get("icaoId"),
        "issueTime": issue_time,
        "validTimeFrom": t.get("validTimeFrom"),
        "validTimeTo": t.get("validTimeTo"),
        "rawTAF": t.get("rawTAF"),
    }
    append_csv(pd.DataFrame([row]), TAF_CSV)
    logger.info("TAF VVTS mới (issueTime=%s): %s", issue_time, row["rawTAF"])


def _extract_hourly_index(hourly_times: list[str], obs_time: str) -> int | None:
    """Tìm chỉ số giờ tương ứng với obsTime (YYYY-MM-DDTHH:00) trong mảng hourly.time của Open-Meteo."""
    if not hourly_times or not obs_time or len(obs_time) < 13:
        return None
    hour_key = f"{obs_time[:13]}:00"
    try:
        return hourly_times.index(hour_key)
    except ValueError:
        return None


def fetch_open_meteo(now: datetime) -> None:
    """Lấy thời tiết Open-Meteo (CAPE, gió giật, gió 850hPa) tại tâm TSN và 4 điểm vành đai 25 NM."""
    resp = requests.get(OPEN_METEO_URL, headers=REQUEST_HEADERS, timeout=20)
    if resp.status_code != 200:
        logger.warning("Open-Meteo API trả về mã lỗi HTTP %s", resp.status_code)
        return

    payload = resp.json()
    points_data = payload if isinstance(payload, list) else [payload]
    if len(points_data) != len(OPEN_METEO_POINTS):
        logger.warning("Open-Meteo trả về %d điểm (kỳ vọng %d).", len(points_data), len(OPEN_METEO_POINTS))

    rows: list[dict] = []
    recorded_str = now.strftime("%Y-%m-%d %H:%M:%S")

    for (point_id, req_lat, req_lon), item in zip(OPEN_METEO_POINTS, points_data):
        curr = item.get("current") or {}
        hourly = item.get("hourly") or {}
        obs_time = str(curr.get("time") or "")
        if not obs_time:
            continue

        dedup_key = (point_id, obs_time)
        if dedup_key in seen_openmeteo_keys:
            continue

        h_times = hourly.get("time") or []
        h_idx = _extract_hourly_index(h_times, obs_time)

        def _h_val(field: str, offset: int = 0):
            arr = hourly.get(field) or []
            if h_idx is not None and 0 <= h_idx + offset < len(arr):
                return arr[h_idx + offset]
            return None

        rows.append(
            {
                "recorded_at": recorded_str,
                "point_id": point_id,
                "req_lat": req_lat,
                "req_lon": req_lon,
                "grid_lat": item.get("latitude"),
                "grid_lon": item.get("longitude"),
                "obsTime": obs_time,
                "temperature_2m": curr.get("temperature_2m"),
                "precipitation": curr.get("precipitation"),
                "rain": curr.get("rain"),
                "cloud_cover": curr.get("cloud_cover"),
                "wind_speed_10m": curr.get("wind_speed_10m"),
                "wind_direction_10m": curr.get("wind_direction_10m"),
                "wind_gusts_10m": curr.get("wind_gusts_10m"),
                "cape": _h_val("cape"),
                "cape_next_1h": _h_val("cape", 1),
                "wind_speed_850hPa": _h_val("wind_speed_850hPa"),
                "wind_direction_850hPa": _h_val("wind_direction_850hPa"),
                "precip_prob": _h_val("precipitation_probability"),
                "precip_prob_next_1h": _h_val("precipitation_probability", 1),
            }
        )
        seen_openmeteo_keys.add(dedup_key)

    if rows:
        append_csv(pd.DataFrame(rows), OPEN_METEO_CSV)
        center = next((r for r in rows if r["point_id"] == "CENTER_VVTS"), rows[0])
        logger.info(
            "Open-Meteo %d điểm mới (obsTime=%s): TSN wind_gust=%.1f, CAPE=%s, 850hPa=%.1f",
            len(rows),
            center["obsTime"],
            center["wind_gusts_10m"] or 0.0,
            center["cape"],
            center["wind_speed_850hPa"] or 0.0,
        )


def fetch_nearby_metar(now: datetime) -> None:
    """Lấy METAR 7 sân bay Việt Nam để theo dõi xu hướng thời tiết khu vực."""
    resp = requests.get(NEARBY_METAR_URL, headers=REQUEST_HEADERS, timeout=20)
    if resp.status_code != 200:
        logger.warning("Nearby METAR API trả về mã lỗi HTTP %s", resp.status_code)
        return
    data = resp.json()
    if not data:
        logger.warning("Nearby METAR API trả về danh sách rỗng.")
        return

    rows: list[dict] = []
    updated_ids: list[str] = []
    recorded_str = now.strftime("%Y-%m-%d %H:%M:%S")

    for m in data:
        icao = str(m.get("icaoId") or "").strip()
        rep_time = str(m.get("reportTime") or "").strip()
        if not icao or not rep_time:
            continue
        if last_nearby_metar_times.get(icao) == rep_time:
            continue

        raw_ob = str(m.get("rawOb") or "")
        clouds = m.get("clouds") or []
        clouds_summary = ";".join(
            f"{c.get('cover', '')}{c.get('base', '')}" for c in clouds if isinstance(c, dict)
        )
        has_conv = int("TCU" in raw_ob or "CB" in raw_ob or any(c.get("type") in {"TCU", "CB"} for c in clouds if isinstance(c, dict)))

        rows.append(
            {
                "recorded_at": recorded_str,
                "icaoId": icao,
                "reportTime": rep_time,
                "temp": m.get("temp"),
                "dewp": m.get("dewp"),
                "wdir": m.get("wdir"),
                "wspd": m.get("wspd"),
                "wgst": m.get("wgst"),
                "visib": m.get("visib"),
                "altim": m.get("altim"),
                "wxString": m.get("wxString"),
                "fltCat": m.get("fltCat"),
                "has_convective_cloud": has_conv,
                "clouds_summary": clouds_summary,
                "rawOb": raw_ob,
            }
        )
        last_nearby_metar_times[icao] = rep_time
        updated_ids.append(icao)

    if rows:
        append_csv(pd.DataFrame(rows), NEARBY_METAR_CSV)
        logger.info("Nearby METAR mới (%d trạm): %s", len(updated_ids), ", ".join(updated_ids))


def _is_vvhm_sigmet(sig: dict) -> bool:
    """Kiểm tra SIGMET có liên quan FIR Hồ Chí Minh / vùng lân cận Việt Nam hay không."""
    fir_id = str(sig.get("firId") or "").strip().upper()
    if fir_id in SIGMET_WATCH_FIRS:
        return True
    for pt in sig.get("coords") or []:
        try:
            lat = float(pt.get("lat"))
            lon = float(pt.get("lon"))
            if 7.0 <= lat <= 14.0 and 103.0 <= lon <= 111.0:
                return True
        except Exception:
            continue
    return False


def fetch_isigmet(now: datetime) -> None:
    """Lấy cảnh báo thời tiết nguy hiểm SIGMET đang hiệu lực quanh FIR Việt Nam."""
    resp = requests.get(SIGMET_URL, headers=REQUEST_HEADERS, timeout=20)
    if resp.status_code != 200:
        logger.warning("ISIGMET API trả về mã lỗi HTTP %s", resp.status_code)
        return
    data = resp.json()
    if not isinstance(data, list):
        return

    rows: list[dict] = []
    recorded_str = now.strftime("%Y-%m-%d %H:%M:%S")
    for sig in data:
        if not _is_vvhm_sigmet(sig):
            continue
        dedup_key = (
            str(sig.get("firId") or ""),
            str(sig.get("seriesId") or ""),
            str(sig.get("validTimeFrom") or ""),
            str(sig.get("hazard") or ""),
        )
        if dedup_key in seen_sigmet_keys:
            continue

        rows.append(
            {
                "recorded_at": recorded_str,
                "icaoId": sig.get("icaoId"),
                "firId": sig.get("firId"),
                "firName": sig.get("firName"),
                "seriesId": sig.get("seriesId"),
                "hazard": sig.get("hazard"),
                "qualifier": sig.get("qualifier"),
                "base": sig.get("base"),
                "top": sig.get("top"),
                "validTimeFrom": sig.get("validTimeFrom"),
                "validTimeTo": sig.get("validTimeTo"),
                "coords": json.dumps(sig.get("coords") or [], ensure_ascii=False),
                "rawSigmet": sig.get("rawSigmet"),
            }
        )
        seen_sigmet_keys.add(dedup_key)

    if rows:
        append_csv(pd.DataFrame(rows), SIGMET_CSV)
        firs = sorted({str(r["firId"]) for r in rows})
        logger.info("SIGMET khu vực mới: %d bản tin (%s)", len(rows), ", ".join(firs))


def fetch_adsb(now: datetime) -> None:
    """Lấy dữ liệu tàu bay ADS-B quanh Tân Sơn Nhất từ adsb.lol."""
    global lol_cooldown_until
    if time.time() < lol_cooldown_until:
        remain = int(lol_cooldown_until - time.time())
        logger.info("Đang tạm nghỉ adsb.lol do giới hạn 429 (còn %ss).", remain)
        return

    headers = {"User-Agent": "TSN-STGNN-Research/1.0"}
    if ADSB_LOL_API_KEY:
        headers["x-api-key"] = ADSB_LOL_API_KEY

    resp = requests.get(ADSB_LOL_URL, headers=headers, timeout=20)
    if resp.status_code == 429:
        retry_after = int(resp.headers.get("Retry-After", 300))
        lol_cooldown_until = time.time() + retry_after
        logger.warning("adsb.lol bị giới hạn HTTP 429, tạm nghỉ %ss.", retry_after)
        return
    if resp.status_code != 200:
        logger.warning("adsb.lol trả về lỗi HTTP %s", resp.status_code)
        return

    ac = resp.json().get("ac", [])
    if not ac:
        if 6 <= now.hour < 22:
            logger.warning("Bất thường ban ngày: 0 tàu bay trong vùng quét (adsb.lol).")
        else:
            logger.info("Không có tàu bay nào trong vùng quét (adsb.lol).")
        return

    df = pd.DataFrame(ac)
    df["recorded_at"] = now.strftime("%Y-%m-%d %H:%M:%S")
    df["source"] = "adsb.lol"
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
    logger.info("adsb.lol: tổng=%d | mặt đất=%d -> %s", len(df), len(df_ground), all_csv)


def run_cycle(now: datetime, periodic_jobs: list[dict], force_weather: bool = False) -> None:
    """Thực hiện 1 chu kỳ thu thập thời tiết (theo chu kỳ hoặc ép chạy) và dữ liệu ADS-B."""
    now_ts = time.time()
    for job in periodic_jobs:
        if force_weather or (now_ts - job["last_ts"] >= job["interval"]):
            try:
                job["fn"](now)
                job["last_ts"] = now_ts
            except Exception as e:
                logger.warning("Lỗi kết nối %s: %s", job["name"], e)

    try:
        fetch_adsb(now)
    except Exception as e:
        logger.warning("Lỗi kết nối adsb.lol: %s", e)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Thu thập dữ liệu ADS-B và thời tiết sân bay Tân Sơn Nhất (VVTS).")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Chạy đúng 1 chu kỳ rồi thoát (phù hợp chạy định kỳ trên GitHub Actions / cron).",
    )
    args = parser.parse_args()

    key_mode = "Có API Key (1.000 req/ngày)" if ADSB_LOL_API_KEY else "Không API Key (500 req/ngày)"
    periodic_jobs = [
        {"name": "METAR VVTS", "interval": METAR_INTERVAL_SECONDS, "fn": fetch_metar, "last_ts": 0.0},
        {"name": "TAF VVTS", "interval": TAF_INTERVAL_SECONDS, "fn": fetch_taf, "last_ts": 0.0},
        {"name": "Open-Meteo Ring", "interval": OPEN_METEO_INTERVAL_SECONDS, "fn": fetch_open_meteo, "last_ts": 0.0},
        {"name": "Nearby METAR VN", "interval": NEARBY_METAR_INTERVAL_SECONDS, "fn": fetch_nearby_metar, "last_ts": 0.0},
        {"name": "ISIGMET VVHM", "interval": SIGMET_INTERVAL_SECONDS, "fn": fetch_isigmet, "last_ts": 0.0},
    ]

    if args.once:
        logger.info("Chạy 1 chu kỳ thu thập TSN [--once | %s]", key_mode)
        run_cycle(now_vn(), periodic_jobs, force_weather=True)
    else:
        logger.info(
            "Khởi động thu thập TSN [%s] | Bán kính=%sNM | Ngày=%ss, Đêm=%ss | METAR/OpenMeteo/Nearby/SIGMET=%sp | TAF=%sp | Log=%s",
            key_mode,
            DIST,
            DAY_INTERVAL_SECONDS,
            NIGHT_INTERVAL_SECONDS,
            METAR_INTERVAL_SECONDS // 60,
            TAF_INTERVAL_SECONDS // 60,
            LOG_FILE,
        )
        try:
            while True:
                cycle_start = time.monotonic()
                now = now_vn()
                run_cycle(now, periodic_jobs, force_weather=False)

                interval = get_current_interval(now)
                elapsed = time.monotonic() - cycle_start
                if elapsed > interval:
                    logger.warning("Chu kỳ xử lý mất %.1fs (vượt ngưỡng %ss).", elapsed, interval)
                time.sleep(max(0.0, interval - elapsed))
        except KeyboardInterrupt:
            logger.info("Người dùng đã dừng quét (Ctrl+C).")
