# Thu thập & Tiền xử lý Dữ liệu Sân bay Tân Sơn Nhất (VVTS / SGN)

Dự án thu thập dữ liệu thời gian thực và bản đồ hạ tầng mặt đất sân bay quốc tế Tân Sơn Nhất phục vụ nghiên cứu:
> **Mô hình học sâu đồ thị không gian – thời gian (ST-GNN) nhằm dự báo sớm nguy cơ ùn tắc đường lăn sân bay, định hướng ứng dụng tại Việt Nam.**

---

## 1. Cấu trúc thư mục

```text
DataMining_NCKH/
├── fetch_tsn_aircraft.py   # Script chính chạy liên tục thu thập ADS-B & thời tiết METAR
├── fetch_tsn_osm.py        # Script tải bản đồ hạ tầng sân bay từ OpenStreetMap (chạy 1 lần)
├── build_tsn_graph.py      # Script dựng đồ thị mạng lưới mặt đất (Nodes & Edges) từ OSM
├── tsn_osm_aeroway.json    # Dữ liệu hạ tầng gốc từ OpenStreetMap
├── tsn_graph_nodes.csv     # Bảng các nút đồ thị sân bay (957 nút)
├── tsn_graph_edges.csv     # Bảng các cạnh đồ thị đường lăn/đường băng (928 cạnh)
├── data/                   # Thư mục chứa dữ liệu động thu thập theo ngày (tự tạo khi chạy)
│   ├── tsn_all_aircraft_YYYY-MM-DD.csv
│   ├── tsn_ground_aircraft_YYYY-MM-DD.csv
│   └── tsn_weather_metar.csv
├── logs/                   # Thư mục chứa log chạy và cảnh báo bất thường (tự tạo khi chạy)
│   └── collector.log
└── README.md
```

---

## 2. Nguồn dữ liệu & Cách thức thu thập

### A. Dữ liệu chuyển động tàu bay (ADS-B)
- **Nguồn chính:** `https://opendata.adsb.fi/api/v2/lat/10.8188/lon/106.6519/dist/15` (miễn phí, cho phép tới 1 req/giây).
- **Nguồn bổ sung:** `https://api.adsb.lol/v2/lat/10.8188/lon/106.6519/dist/15` (miễn phí không cần API key với hạn mức tối đa 500 req/ngày).
- **Vùng quét:** Tâm tại sân bay Tân Sơn Nhất (`10.8188, 106.6519`), bán kính **15 hải lý**.
- **Chiến lược quét & gộp nguồn:**
  - **Ban ngày (`05:30 – 23:30`):** Gọi `adsb.fi` mỗi **30 giây/lần** để đủ độ mịn phục vụ bài toán đường lăn và dự báo ST-GNN.
  - **Ban đêm (`23:30 – 05:30`):** Giảm xuống **180 giây/lần** (3 phút) để tiết kiệm băng thông và dung lượng.
  - **Bổ sung `adsb.lol` mỗi 300 giây/lần** (`288 req/ngày < 500 req/ngày`), gộp trùng theo mã tàu bay `hex` (nếu trùng, giữ bản ghi có `seen_pos` nhỏ hơn tức vị trí mới hơn) nhằm tăng độ phủ sóng tàu bay mặt đất.
  - **Chuẩn hóa & lưu trữ:** Cố định danh sách **27 cột chuẩn** (`ADSB_COLUMNS`) tránh lệch cột, tự tách file theo ngày (`YYYY-MM-DD`) trong `data/`, tách riêng tập tàu bay mặt đất (`alt_baro == "ground"`).

### B. Dữ liệu thời tiết sân bay (METAR)
- **Nguồn:** AviationWeather.gov (`https://aviationweather.gov/api/data/metar?ids=VVTS&format=json`).
- **Tần suất:** Quét mỗi **15 phút/lần** (`900 giây`) để bắt kịp cả bản tin định kỳ (30 phút) lẫn bản tin đột xuất (**SPECI**) khi có mưa giông/gió giật.
- **Chống trùng:** Tự đọc `obsTime` cuối cùng khi khởi động và chỉ ghi thêm vào `data/tsn_weather_metar.csv` khi xuất hiện `obsTime` mới.

### C. Dữ liệu hạ tầng tĩnh & đồ thị mặt đất (OSM)
- **Nguồn:** OpenStreetMap thông qua Overpass API (`overpass-api.de`, `overpass.kumi.systems`, `maps.mail.ru`).
- **Cách thực hiện:** Tải toàn bộ đối tượng `aeroway` trong bounding box Tân Sơn Nhất (`10.805–10.835`, `106.625–106.680`), chuyển đổi thành đồ thị có trọng số khoảng cách (mét) phục vụ *map-matching* và xây dựng ma trận kề cho ST-GNN.

---

## 3. Tác dụng của các script và các hàm

### 3.1. `fetch_tsn_aircraft.py`
| Hàm | Tác dụng |
| :--- | :--- |
| `setup_logger()` | Khởi tạo bộ ghi log xoay vòng (`logs/collector.log`, tối đa 5 MB × 5 file) ghi song song ra console và file log. |
| `get_current_interval(now)` | Trả về chu kỳ quét hiện tại (`30s` ban ngày `05:30–23:30`, `180s` ban đêm). |
| `append_csv(df, path)` | Ghi nối tiếp DataFrame vào file CSV (tự tạo thư mục và header nếu chưa có; bắt lỗi khóa file `PermissionError`). |
| `load_last_obs_time(path)` | Đọc `obsTime` gần nhất trong `data/tsn_weather_metar.csv` lúc khởi động để tránh ghi trùng bản tin cũ. |
| `fetch_metar(now)` | Lấy bản tin METAR mới nhất của `VVTS` từ AviationWeather và lưu khi có `obsTime` mới. |
| `query_adsb_source(url, source_name, now)` | Gọi API một nguồn ADS-B, gắn nhãn `source`, tự xử lý giới hạn `HTTP 429` (`Retry-After`) và đặt thời gian chờ `lol_cooldown_until`. |
| `fetch_adsb(now, include_lol)` | Gọi `adsb.fi` (và `adsb.lol` khi đến chu kỳ 300s), gộp theo `hex`, chuẩn hóa 27 cột, kiểm tra thiếu tọa độ, ghi ra file tổng và file mặt đất theo ngày. |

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
| `source` | Nguồn API cung cấp bản ghi (`adsb.fi` hoặc `adsb.lol`). |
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
- **`INFO`:** Kết quả từng chu kỳ (tổng số tàu bay, số tàu bay mặt đất, sản lượng từng nguồn `adsb.fi` / `adsb.lol`), bản tin METAR mới.
- **`WARNING`:**
  - Nguồn API bị giới hạn `HTTP 429` (kèm thời gian tạm nghỉ `Retry-After`) hoặc trả về mã lỗi HTTP khác `200`.
  - Mất kết nối / timeout ở một trong các nguồn (`adsb.fi`, `adsb.lol`, `METAR`).
  - **Bất thường ban ngày:** Không ghi nhận được tàu bay nào (`0` tàu bay) trong khung giờ `06:00–22:00`.
  - Thiếu tọa độ `lat`/`lon` trong bản ghi thu được hoặc thời gian xử lý chu kỳ vượt quá `interval`.
- **`ERROR`:** Lỗi `PermissionError` khi file CSV đang bị khóa bởi phần mềm khác (như Excel), cả 2 nguồn ADS-B cùng mất kết nối, hoặc ngoại lệ không mong muốn.

---

## 6. Hướng dẫn chạy thu thập liên tục

1. Đảm bảo đã cài thư viện cần thiết:
   ```powershell
   pip install requests pandas
   ```
2. Trên Windows, cắm sạc và tắt chế độ tự ngủ (*Settings → System → Power & battery → Screen and sleep → Put my device to sleep: Never*).
3. Chạy thu thập dữ liệu:
   ```powershell
   python fetch_tsn_aircraft.py
   ```
4. Nhấn `Ctrl + C` để dừng an toàn. Không mở các file CSV đang được ghi trực tiếp bằng Excel trong lúc script chạy (nếu cần kiểm tra nhanh, hãy xem bằng VS Code hoặc copy sang file khác).
