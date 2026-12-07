import csv
import io
import json
import math
import os
import requests
import pandas as pd

TSN_LAT = 10.8188
TSN_LON = 106.6519
NAVAID_RADIUS_NM = 60.0

RUNWAYS_URL = "https://davidmegginson.github.io/ourairports-data/runways.csv"
NAVAIDS_URL = "https://davidmegginson.github.io/ourairports-data/navaids.csv"
DOC8643_URL = "https://opensky-network.org/datasets/metadata/doc8643AircraftTypes.csv"
AWC_AIRPORT_URL = "https://aviationweather.gov/api/data/airport?ids=VVTS&format=json"

STATIC_DIR = "static"
HEADERS = {"User-Agent": "TSN-STGNN-Research/1.0"}


def haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tính khoảng cách đại vòng (hải lý) giữa 2 tọa độ địa lý."""
    r_nm = 3440.065
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_nm * math.asin(math.sqrt(a))


def fetch_ourairports_runways() -> str:
    """Tải dữ liệu đường băng chuẩn cho VVTS từ OurAirports."""
    resp = requests.get(RUNWAYS_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))
    df_vvts = df[df["airport_ident"] == "VVTS"].copy()
    out_path = os.path.join(STATIC_DIR, "tsn_runways.csv")
    df_vvts.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[1/4] Đường băng VVTS: {len(df_vvts)} dòng -> {out_path}")
    return out_path


def fetch_ourairports_navaids() -> str:
    """Tải các đài dẫn đường (VOR/DME, NDB...) gắn với VVTS hoặc trong bán kính 60 NM."""
    resp = requests.get(NAVAIDS_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.text))

    def _dist(row) -> float:
        try:
            return round(haversine_nm(TSN_LAT, TSN_LON, float(row["latitude_deg"]), float(row["longitude_deg"])), 2)
        except Exception:
            return float("inf")

    df["distance_nm_from_tsn"] = df.apply(_dist, axis=1)
    mask = (df["associated_airport"] == "VVTS") | (df["distance_nm_from_tsn"] <= NAVAID_RADIUS_NM)
    df_sub = df[mask].sort_values("distance_nm_from_tsn").copy()
    out_path = os.path.join(STATIC_DIR, "tsn_navaids.csv")
    df_sub.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[2/4] Đài dẫn đường quanh TSN (<= {NAVAID_RADIUS_NM:.0f} NM): {len(df_sub)} đài -> {out_path}")
    return out_path


def fetch_doc8643_lookup() -> str:
    """Tải bảng tra ICAO Doc 8643 (nhiễu động WTC, loại động cơ) và chuẩn hóa 1-1 theo Designator."""
    resp = requests.get(DOC8643_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    df = pd.DataFrame(reader)
    cols = [
        "Designator",
        "WTC",
        "EngineType",
        "EngineCount",
        "AircraftDescription",
        "Description",
        "ManufacturerCode",
        "ModelFullName",
    ]
    df = df[[c for c in cols if c in df.columns]].copy()
    df["Designator"] = df["Designator"].astype(str).str.strip()
    df = df[df["Designator"] != ""]
    # Giữ bản ghi đầu tiên cho mỗi mã loại ICAO để join 1-1 với cột t trong ADS-B không bị nhân dòng
    df = df.drop_duplicates(subset=["Designator"], keep="first").sort_values("Designator")
    out_path = os.path.join(STATIC_DIR, "aircraft_wtc_lookup.csv")
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"[3/4] Bảng tra ICAO Doc 8643: {len(df)} mã tàu bay -> {out_path}")
    return out_path


def fetch_awc_airport_info() -> str:
    """Tải metadata sân bay VVTS từ AviationWeather."""
    resp = requests.get(AWC_AIRPORT_URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    out_path = os.path.join(STATIC_DIR, "tsn_airport_info.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"[4/4] Metadata sân bay VVTS -> {out_path}")
    return out_path


def main() -> None:
    os.makedirs(STATIC_DIR, exist_ok=True)
    print("Đang tải dữ liệu tĩnh hàng không cho khu vực Tân Sơn Nhất (VVTS)...")
    fetch_ourairports_runways()
    fetch_ourairports_navaids()
    fetch_doc8643_lookup()
    fetch_awc_airport_info()
    print("Hoàn tất tải dữ liệu tĩnh vào thư mục static/!")


if __name__ == "__main__":
    main()
