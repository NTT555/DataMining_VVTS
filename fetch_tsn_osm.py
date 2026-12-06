import json
from collections import Counter
import requests
import pandas as pd

# Bounding box sân bay Tân Sơn Nhất (VVTS)
SOUTH, WEST, NORTH, EAST = 10.805, 106.625, 10.835, 106.680
OVERPASS_URLS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

QUERY = f"""
[out:json][timeout:60];
(
  node["aeroway"]({SOUTH},{WEST},{NORTH},{EAST});
  way["aeroway"]({SOUTH},{WEST},{NORTH},{EAST});
  relation["aeroway"]({SOUTH},{WEST},{NORTH},{EAST});
);
out body;
>;
out skel qt;
"""


def main() -> None:
    print("Đang tải dữ liệu hạ tầng sân bay Tân Sơn Nhất từ OpenStreetMap...")
    headers = {"User-Agent": "TSN-DataMining-Research/1.0"}
    data = None
    for url in OVERPASS_URLS:
        try:
            print(f"Thử máy chủ: {url}")
            resp = requests.post(url, data={"data": QUERY}, headers=headers, timeout=60)
            resp.raise_for_status()
            data = resp.json()
            break
        except Exception as e:
            print(f"  Thất bại ({e}), thử máy chủ khác...")
    if data is None:
        raise RuntimeError("Không thể kết nối tới các máy chủ Overpass API.")

    with open("tsn_osm_aeroway.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    elements = data.get("elements", [])
    nodes_coord = {
        el["id"]: (el["lat"], el["lon"])
        for el in elements
        if el["type"] == "node" and "lat" in el and "lon" in el
    }

    type_counts = Counter()
    rows = []
    way_node_refs = []

    for el in elements:
        tags = el.get("tags", {})
        aeroway = tags.get("aeroway")
        if not aeroway:
            continue
        type_counts[aeroway] += 1

        lat = el.get("lat")
        lon = el.get("lon")
        node_ids = el.get("nodes", [])
        if el["type"] == "way" and node_ids:
            coords = [nodes_coord[nid] for nid in node_ids if nid in nodes_coord]
            if coords:
                lat = sum(c[0] for c in coords) / len(coords)
                lon = sum(c[1] for c in coords) / len(coords)
            way_node_refs.append((el["id"], aeroway, tags.get("ref") or tags.get("name"), node_ids))

        rows.append({
            "osm_type": el["type"],
            "osm_id": el["id"],
            "aeroway": aeroway,
            "ref": tags.get("ref"),
            "name": tags.get("name"),
            "center_lat": round(lat, 6) if lat is not None else None,
            "center_lon": round(lon, 6) if lon is not None else None,
            "num_nodes": len(node_ids) if node_ids else 1,
        })

    df = pd.DataFrame(rows)
    df.to_csv("tsn_osm_features.csv", index=False, encoding="utf-8-sig")

    # Kiểm tra kết nối vật lý (các node dùng chung giữa taxiway và runway = Runway Access Point)
    taxiway_nodes = {}
    runway_nodes = {}
    for wid, aeroway, label, nids in way_node_refs:
        if aeroway == "taxiway":
            for nid in nids:
                taxiway_nodes.setdefault(nid, []).append(label or str(wid))
        elif aeroway == "runway":
            for nid in nids:
                runway_nodes.setdefault(nid, []).append(label or str(wid))

    access_node_ids = set(taxiway_nodes.keys()) & set(runway_nodes.keys())
    access_rows = []
    for nid in sorted(access_node_ids):
        if nid in nodes_coord:
            access_rows.append({
                "node_id": nid,
                "lat": round(nodes_coord[nid][0], 6),
                "lon": round(nodes_coord[nid][1], 6),
                "taxiways": ", ".join(sorted(set(taxiway_nodes[nid]))),
                "runways": ", ".join(sorted(set(runway_nodes[nid]))),
            })

    df_access = pd.DataFrame(access_rows)
    df_access.to_csv("tsn_runway_access_points.csv", index=False, encoding="utf-8-sig")

    print("\n--- Thống kê đối tượng aeroway tại Tân Sơn Nhất ---")
    for k, v in type_counts.most_common():
        print(f"  {k}: {v}")
    print(f"\nSố Runway Access Points (giao điểm Taxiway - Runway): {len(df_access)}")
    if not df_access.empty:
        print(df_access.head(10).to_string(index=False))
    print("\nĐã lưu: tsn_osm_aeroway.json, tsn_osm_features.csv, tsn_runway_access_points.csv")


if __name__ == "__main__":
    main()
