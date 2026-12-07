# Thu thập & Tiền xử lý Dữ liệu Sân bay Tân Sơn Nhất (VVTS / SGN)

Dự án thu thập dữ liệu thời gian thực và bản đồ hạ tầng mặt đất sân bay quốc tế Tân Sơn Nhất phục vụ nghiên cứu:
> **Mô hình học sâu đồ thị không gian – thời gian (ST-GNN) nhằm dự báo sớm nguy cơ ùn tắc đường lăn sân bay, định hướng ứng dụng tại Việt Nam.**

---

## 1. Cấu trúc thư mục

```text
DataMining_NCKH/
├── fetch_tsn_aircraft.py         # Script chính chạy liên tục thu thập ADS-B, METAR/TAF, Open-Meteo, SIGMET
├── fetch_static_aviation_data.py # Script tải 1 lần dữ liệu tĩnh (Runways, Navaids, ICAO Doc8643, Airport Info)
├── fetch_tsn_osm.py              # Script tải bản đồ hạ tầng sân bay từ OpenStreetMap (chạy 1 lần)
├── build_tsn_graph.py            # Script dựng đồ thị mạng lưới mặt đất (Nodes & Edges) từ OSM
├── static/                       # Dữ liệu tĩnh tham chiếu sân bay & tàu bay (tự tạo khi chạy fetch_static_aviation_data.py)
│   ├── tsn_runways.csv           # Tọa độ & hướng thật 2 đường băng 07L/25R & 07R/25L (OurAirports)
│   ├── tsn_navaids.csv           # 9 đài dẫn đường VOR-DME/NDB quanh TSN <= 60 NM (OurAirports)
│   ├── aircraft_wtc_lookup.csv   # Bảng tra ICAO Doc 8643: hạng nhiễu động WTC (H/M/L) & động cơ (2.640 mã)
│   └── tsn_airport_info.json     # Metadata sân bay VVTS (AviationWeather)
├── tsn_osm_aeroway.json          # Dữ liệu hạ tầng gốc từ OpenStreetMap
├── tsn_graph_nodes.csv           # Bảng các nút đồ thị sân bay (957 nút)
├── tsn_graph_edges.csv           # Bảng các cạnh đồ thị đường lăn/đường băng (928 cạnh)
├── data/                         # Thư mục chứa dữ liệu động thu thập theo ngày (tự tạo khi chạy)
│   ├── tsn_all_aircraft_YYYY-MM-DD.csv
│   ├── tsn_ground_aircraft_YYYY-MM-DD.csv
│   ├── tsn_weather_metar.csv
│   ├── tsn_weather_taf.csv
│   ├── tsn_weather_openmeteo_ring.csv # Thời tiết 5 điểm (tâm TSN + vành đai 25 NM: CAPE, gió giật, gió 850hPa)
│   ├── vn_nearby_metar.csv            # METAR 7 sân bay Việt Nam (VVTS, VVCT, VVPQ, VVCR, VVDL, VVDN, VVNB)
│   └── vvhm_sigmet.csv                # Cảnh báo giông/nhiễu động SIGMET FIR Hồ Chí Minh & lân cận
├── logs/                   # Thư mục chứa log chạy và cảnh báo bất thường (tự tạo khi chạy)
│   └── collector.log
├── visualization/          # Thư mục script tạo biểu đồ trực quan cập nhật từ dữ liệu mới nhất
│   ├── data_loader.py
│   ├── plot_airport_graph.py
│   ├── plot_airspace_trajectories.py
│   ├── plot_traffic_and_weather.py
│   ├── run_all.py
│   └── output/             # Ảnh PNG và bản đồ HTML tương tác sinh ra
└── README.md
```

---

## 2. Nguồn dữ liệu & Cách thức thu thập

### A. Dữ liệu chuyển động tàu bay (ADS-B)
- **Nguồn:** `https://api.adsb.lol/v2/lat/10.8188/lon/106.6519/dist/40` (qua thử nghiệm thực tế tại Tân Sơn Nhất, `adsb.fi` không có phủ sóng nên đã loại bỏ).
- **Vùng quét:** Tâm tại sân bay Tân Sơn Nhất (`10.8188, 106.6519`), bán kính **40 hải lý** (vẫn chỉ tốn 1 request/lần gọi nhưng bắt được sớm tàu bay đang tiếp cận từ xa trước lúc hạ cánh 5–15 phút để ước lượng áp lực lưu lượng đến cho ST-GNN).
- **Chiến lược quét tối ưu theo hạn mức ngày:**
  - **Không dùng API Key (giới hạn `500 req/ngày`):** Ban ngày (`05:30–23:00`) quét **150 giây/lần** (`~420 req`), ban đêm (`23:00–05:30`) quét **360 giây/lần** (`~65 req`) → tổng `~485 req/ngày`.
  - **Có Free API Key (`ADSB_LOL_API_KEY`, giới hạn `1.000 req/ngày`):** Ban ngày quét **75 giây/lần** (`~840 req`), ban đêm **180 giây/lần** (`~130 req`) → tổng `~970 req/ngày`. Truyền key qua biến môi trường `ADSB_LOL_API_KEY` (header `x-api-key`).
  - **Chuẩn hóa & lưu trữ:** Cố định danh sách **27 cột chuẩn** (`ADSB_COLUMNS`) tránh lệch cột, tự tách file theo ngày (`YYYY-MM-DD`) trong `data/`, tách riêng tập tàu bay mặt đất (`alt_baro == "ground"`).

### B. Dữ liệu thời tiết & cảnh báo không phận (METAR, TAF, Open-Meteo, SIGMET)
- **AviationWeather.gov (`VVTS` & khu vực):**
  - `METAR VVTS` quét **15 phút/lần** (`900s`) lưu `data/tsn_weather_metar.csv`; `TAF VVTS` quét **60 phút/lần** (`3600s`) lưu `data/tsn_weather_taf.csv`.
  - `Nearby METAR` quét **15 phút/lần** cho 7 trạm Việt Nam (`VVTS, VVCT, VVPQ, VVCR, VVDL, VVDN, VVNB`) lưu vào `data/vn_nearby_metar.csv` (tự gắn cờ mây đối lưu `has_convective_cloud` khi xuất hiện `TCU`/`CB`).
  - `ISIGMET` quét **15 phút/lần**, lọc các cảnh báo thời tiết nguy hiểm thuộc `VVHM`/`VVHN`/`VDPP`/`WSSS`/`WSJC` hoặc vùng tọa độ Nam Bộ (`lat 7..14`, `lon 103..111`) lưu vào `data/vvhm_sigmet.csv`.
- **Open-Meteo API (`api.open-meteo.com`, miễn phí không cần key):**
  - Quét **15 phút/lần** trong 1 request cho **5 điểm** (`CENTER_VVTS` và 4 cửa ngõ vành đai ~25 NM: `NE_25NM`, `SW_25NM`, `NW_25NM`, `SE_25NM`).
  - Thu thập nhiệt độ, lượng mưa, mây, gió 10 m, gió giật (`wind_gusts_10m`), chỉ số đối lưu gây giông (`cape`, `cape_next_1h`), gió tầng trên (`wind_speed_850hPa`, `wind_direction_850hPa`) và xác suất mưa (`precip_prob`, `precip_prob_next_1h`) vào `data/tsn_weather_openmeteo_ring.csv`.
- **Chống trùng:** Tự đọc `obsTime` / `issueTime` / khóa `(point_id, obsTime)` / khóa `(icaoId, reportTime)` / khóa SIGMET khi khởi động để không ghi trùng bản tin cũ.

### C. Dữ liệu hạ tầng tĩnh & đồ thị mặt đất (OSM)
- **Nguồn:** OpenStreetMap thông qua Overpass API (`overpass-api.de`, `overpass.kumi.systems`, `maps.mail.ru`).
- **Cách thực hiện:** Tải toàn bộ đối tượng `aeroway` trong bounding box Tân Sơn Nhất (`10.805–10.835`, `106.625–106.680`), chuyển đổi thành đồ thị có trọng số khoảng cách (mét) phục vụ *map-matching* và xây dựng ma trận kề cho ST-GNN.

---

## 3. Tác dụng của các script và các hàm

### 3.1. `fetch_tsn_aircraft.py`
| Hàm | Tác dụng |
| :--- | :--- |
| `setup_logger()` | Khởi tạo bộ ghi log xoay vòng (`logs/collector.log`, tối đa 5 MB × 5 file) ghi song song ra console và file log. |
| `get_current_interval(now)` | Trả về chu kỳ quét hiện tại theo khung giờ ngày (`05:30–23:00`) / đêm và tự điều chỉnh theo trạng thái `ADSB_LOL_API_KEY`. |
| `append_csv(df, path)` | Ghi nối tiếp DataFrame vào file CSV (tự tạo thư mục và header nếu chưa có; bắt lỗi khóa file `PermissionError`). |
| `load_last_time_col(path, col)` | Đọc mốc thời gian (`obsTime` / `issueTime`) gần nhất từ file CSV lúc khởi động để tránh ghi trùng bản tin cũ. |
| `load_seen_keys(path, cols)` / `load_last_station_times(...)` | Đọc tập khóa đã lưu (`Open-Meteo`, `SIGMET`, `Nearby METAR`) khi khởi động lại script để chống ghi trùng. |
| `fetch_metar(now)` / `fetch_taf(now)` | Lấy METAR (15p) và TAF (60p) cho `VVTS` từ AviationWeather. |
| `fetch_open_meteo(now)` | Gọi Open-Meteo lấy thời tiết + `CAPE` + gió `850 hPa` tại 5 điểm (tâm TSN + vành đai 25 NM) mỗi 15p. |
| `fetch_nearby_metar(now)` | Lấy METAR 7 sân bay Việt Nam mỗi 15p và gắn cờ mây đối lưu `TCU`/`CB`. |
| `fetch_isigmet(now)` | Lấy cảnh báo `ISIGMET` toàn cầu và lọc giữ lại khu vực `VVHM` / Nam Bộ mỗi 15p. |
| `fetch_adsb(now)` | Gọi `api.adsb.lol` (tự gắn header `x-api-key` nếu có key), xử lý `HTTP 429` (`Retry-After`), chuẩn hóa 27 cột, kiểm tra thiếu tọa độ, ghi ra file tổng và file mặt đất theo ngày. |

### 3.2. `fetch_tsn_osm.py`
| Hàm | Tác dụng |
| :--- | :--- |
| `main()` | Gửi truy vấn Overpass API (tự chuyển đổi giữa các mirror nếu lỗi), lưu dữ liệu thô ra `tsn_osm_aeroway.json` và xuất thống kê cơ bản. |

### 3.3. `build_tsn_graph.py`
| Hàm | Tác dụng |
| :--- | :--- |
| `haversine_m(lat1, lon1, lat2, lon2)` | Tính khoảng cách thực tế (mét) giữa hai tọa độ địa lý trên bề mặt Trái Đất. |
| `main()` | Đọc `tsn_osm_aeroway.json`, gộp tags tránh mất dữ liệu từ `out skel qt;`, phân loại vai trò nút (`gate`, `parking_position`, `holding_position`, `runway_access_point`, `junction`...), tính độ dài từng đoạn cạnh và xuất ra `tsn_graph_nodes.csv`, `tsn_graph_edges.csv`. |

---

## 4. Mô tả chi tiết các trường dữ liệu

### 4.1. `data/tsn_all_aircraft_YYYY-MM-DD.csv` & `data/tsn_ground_aircraft_YYYY-MM-DD.csv` (27 cột)
| Cột | Ý nghĩa |
| :--- | :--- |
| `recorded_at` | Thời điểm máy tính ghi nhận dữ liệu (`YYYY-MM-DD HH:MM:SS`). |
| `source` | Nguồn API cung cấp bản ghi (`adsb.lol`). |
| `hex` | Mã định danh ICAO 24-bit duy nhất của tàu bay. |
| `flight` | Số hiệu chuyến bay / callsign (đã loại bỏ khoảng trắng thừa). |
| `r` | Số đăng bạ (registration) của tàu bay (ví dụ `VN-A633`). |
| `t` | Mã loại tàu bay (ví dụ `A321`, `A21N`, `B788`). |
| `lat`, `lon` | Tọa độ vĩ độ, kinh độ hiện tại của tàu bay. |
| `alt_baro` | Độ cao khí áp (feet), hoặc giá trị `"ground"` nếu đang ở trên mặt đất. |
| `alt_geom` | Độ cao hình học GPS (feet). |
| `gs` | Tốc độ mặt đất (ground speed, knots). |
| `ias`, `tas` | Tốc độ chỉ thị (Indicated Airspeed) và tốc độ thực (True Airspeed, knots). |
| `track` | Hướng di chuyển thực tế trên mặt đất/không trung (độ `0–360`). |
| `mag_heading`, `true_heading` | Hướng mũi tàu bay theo từ trường và theo hướng Bắc thực (độ). |
| `baro_rate`, `geom_rate` | Tốc độ lên/xuống (feet/phút). |
| `squawk` | Mã đáp ứng radar (transponder code). |
| `category` | Phân loại kích thước/loại phương tiện ADS-B (ví dụ `A3`, `A5`). |
| `nav_qnh`, `nav_altitude_mcp` | Áp suất QNH và độ cao mục tiêu cài đặt trên buồng lái. |
| `seen_pos`, `seen` | Số giây trôi qua kể từ lần nhận tọa độ / gói tin gần nhất. |
| `rssi` | Cường độ tín hiệu thu được (dBFS). |
| `dst`, `dir` | Khoảng cách (hải lý) và góc phương vị (độ) từ tâm sân bay tới tàu bay. |

### 4.2. `data/tsn_weather_metar.csv` (12 cột)
| Cột | Ý nghĩa |
| :--- | :--- |
| `recorded_at` | Thời điểm máy tính ghi nhận bản tin (`YYYY-MM-DD HH:MM:SS`). |
| `icaoId` | Mã ICAO của sân bay (`VVTS`). |
| `obsTime` | Thời điểm quan trắc chính thức của bản tin METAR (UTC ISO). |
| `temp`, `dewp` | Nhiệt độ không khí và nhiệt độ điểm sương (°C). |
| `wdir`, `wspd`, `wgst` | Hướng gió (độ), tốc độ gió và tốc độ gió giật (knots). |
| `visib` | Tầm nhìn ngang (ví dụ `6+` tương đương > 10 km / `9999`). |
| `altim` | Áp suất khí quyển QNH (hPa). |
| `wxString` | Mã hiện tượng thời tiết đặc biệt (mưa `RA`, giông `TS`, sương mù `FG`...). |
| `rawOb` | Chuỗi bản tin METAR gốc đầy đủ. |

### 4.3. `data/tsn_weather_taf.csv` (6 cột)
- `recorded_at`, `icaoId`, `issueTime` (thời điểm phát hành dự báo), `validTimeFrom`, `validTimeTo` (hiệu lực Unix timestamp), `rawTAF` (chuỗi dự báo thời tiết sắp tới như mưa rào `SHRA`, giông `TSRA`).

### 4.3. `tsn_graph_nodes.csv` (9 cột — 957 nút)
| Cột | Ý nghĩa |
| :--- | :--- |
| `node_id` | ID nút trên OpenStreetMap. |
| `lat`, `lon` | Tọa độ của nút. |
| `node_role` | Vai trò nút: `parking_position` (106), `gate` (19), `holding_position` (17), `runway_access_point` (25), `junction` (140), `taxiway_node` (643), `runway_node` (7). |
| `aeroway_tag` | Tag `aeroway` gốc của nút trên OSM (nếu có). |
| `ref`, `name` | Ký hiệu / tên nút (ví dụ số Gate, tên điểm đỗ). |
| `degree` | Bậc của nút (số đoạn cạnh nối vào nút). |
| `connected_ways` | Danh sách đường lăn/đường băng đi qua nút này. |

### 4.4. `tsn_graph_edges.csv` (11 cột — 928 cạnh)
| Cột | Ý nghĩa |
| :--- | :--- |
| `u`, `v` | ID nút đầu (`u`) và nút cuối (`v`) của đoạn cạnh. |
| `way_id` | ID đoạn đường gốc trên OpenStreetMap. |
| `aeroway` | Loại đường: `taxiway` (867), `taxilane` (31), `runway` (30). |
| `ref`, `name` | Ký hiệu / tên đường lăn hoặc đường băng (ví dụ `07R/25L`, `S1`, `P2`). |
| `length_m` | Chiều dài đoạn nối (mét), dùng làm trọng số cạnh đồ thị. |
| `u_lat`, `u_lon`, `v_lat`, `v_lon` | Tọa độ 2 đầu mút của đoạn cạnh phục vụ trực quan hóa và *map-matching*. |

---

## 5. Theo dõi log & Ghi nhận bất thường (`logs/collector.log`)

Mọi hoạt động và sự cố trong lúc treo máy đều được ghi vào `logs/collector.log`:
- **`INFO`:** Kết quả từng chu kỳ (tổng số tàu bay, số tàu bay mặt đất từ `adsb.lol`), bản tin METAR mới.
- **`WARNING`:**
  - Nguồn API bị giới hạn `HTTP 429` (kèm thời gian tạm nghỉ `Retry-After`) hoặc trả về mã lỗi HTTP khác `200`.
  - Mất kết nối / timeout ở `adsb.lol` hoặc `METAR`.
  - **Bất thường ban ngày:** Không ghi nhận được tàu bay nào (`0` tàu bay) trong khung giờ `06:00–22:00`.
  - Thiếu tọa độ `lat`/`lon` trong bản ghi thu được hoặc thời gian xử lý chu kỳ vượt quá `interval`.
- **`ERROR`:** Lỗi `PermissionError` khi file CSV đang bị khóa bởi phần mềm khác (như Excel) hoặc ngoại lệ không mong muốn khi ghi file.

---

## 6. Hướng dẫn chạy thu thập liên tục

1. Đảm bảo đã cài thư viện cần thiết:
   ```powershell
   pip install requests pandas
   ```
2. Trên Windows, cắm sạc và tắt chế độ tự ngủ (*Settings → System → Power & battery → Screen and sleep → Put my device to sleep: Never*).
3. Chạy thu thập dữ liệu:
   ```powershell
   # Không dùng API key (150s ngày / 360s đêm)
   python fetch_tsn_aircraft.py

   # Hoặc nếu có Free API Key từ adsb.lol (tăng lên 75s ngày / 180s đêm)
   $env:ADSB_LOL_API_KEY="YOUR_API_KEY"
   python fetch_tsn_aircraft.py
   ```
4. Nhấn `Ctrl + C` để dừng an toàn. Không mở các file CSV đang được ghi trực tiếp bằng Excel trong lúc script chạy (nếu cần kiểm tra nhanh, hãy xem bằng VS Code hoặc copy sang file khác).

---

## 7. Trực quan hóa dữ liệu (`visualization/`)

Các script trong `visualization/` chỉ đọc file ở chế độ read-only nên có thể chạy bất cứ lúc nào song song với `fetch_tsn_aircraft.py` mà không khóa file hay làm gián đoạn quá trình thu thập dữ liệu.

```powershell
# Cập nhật toàn bộ 5 biểu đồ trong visualization/output/
python visualization\run_all.py
```

Hoặc chạy riêng từng biểu đồ:
- `python visualization\plot_airport_graph.py` → `airport_graph.png`
- `python visualization\plot_airspace_trajectories.py` → `airspace_trajectories.png`, `airspace_interactive.html`
- `python visualization\plot_traffic_and_weather.py` → `traffic_weather_summary.png`, `altitude_speed_dist.png`
