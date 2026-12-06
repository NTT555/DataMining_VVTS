import json
import math
from collections import Counter, defaultdict
import pandas as pd

OSM_JSON = "tsn_osm_aeroway.json"
NODES_CSV = "tsn_graph_nodes.csv"
EDGES_CSV = "tsn_graph_edges.csv"

MOVEMENT_AEROWAYS = {"taxiway", "taxilane", "runway", "parking_position"}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tính khoảng cách Haversine giữa hai tọa độ (đơn vị: mét)."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def main() -> None:
    with open(OSM_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    elements = data.get("elements", [])
    raw_nodes = {}
    for el in elements:
        if el["type"] == "node" and "lat" in el and "lon" in el:
            nid = el["id"]
            if nid not in raw_nodes:
                raw_nodes[nid] = {
                    "lat": el["lat"],
                    "lon": el["lon"],
                    "tags": dict(el.get("tags", {})),
                }
            else:
                # Gộp tags để tránh bị ghi đè mất tag từ phần 'out skel qt;' của Overpass
                raw_nodes[nid]["tags"].update(el.get("tags", {}))

    edges = []
    node_aeroways = defaultdict(set)
    node_way_labels = defaultdict(set)
    node_degree = Counter()

    for el in elements:
        if el["type"] != "way":
            continue
        tags = el.get("tags", {})
        aeroway = tags.get("aeroway")
        if aeroway not in MOVEMENT_AEROWAYS:
            continue

        node_ids = el.get("nodes", [])
        if len(node_ids) < 2:
            continue

        ref = tags.get("ref")
        name = tags.get("name")
        label = ref or name or f"{aeroway}_{el['id']}"

        for nid in node_ids:
            if nid in raw_nodes:
                node_aeroways[nid].add(aeroway)
                node_way_labels[nid].add(label)

        for i in range(len(node_ids) - 1):
            u, v = node_ids[i], node_ids[i + 1]
            if u not in raw_nodes or v not in raw_nodes or u == v:
                continue
            u_lat, u_lon = raw_nodes[u]["lat"], raw_nodes[u]["lon"]
            v_lat, v_lon = raw_nodes[v]["lat"], raw_nodes[v]["lon"]
            dist_m = round(haversine_m(u_lat, u_lon, v_lat, v_lon), 2)

            edges.append({
                "u": u,
                "v": v,
                "way_id": el["id"],
                "aeroway": aeroway,
                "ref": ref,
                "name": name,
                "length_m": dist_m,
                "u_lat": round(u_lat, 7),
                "u_lon": round(u_lon, 7),
                "v_lat": round(v_lat, 7),
                "v_lon": round(v_lon, 7),
            })
            node_degree[u] += 1
            node_degree[v] += 1

    # Bổ sung các node đơn lẻ có tag đặc biệt (gate, parking_position, holding_position)
    graph_node_ids = set(node_degree.keys())
    for nid, info in raw_nodes.items():
        if info["tags"].get("aeroway") in {"gate", "parking_position", "holding_position"}:
            graph_node_ids.add(nid)

    nodes = []
    for nid in sorted(graph_node_ids):
        info = raw_nodes[nid]
        tags = info["tags"]
        tag_aeroway = tags.get("aeroway")
        ways_set = node_aeroways.get(nid, set())
        deg = node_degree.get(nid, 0)

        if "runway" in ways_set and (ways_set & {"taxiway", "taxilane"}):
            role = "runway_access_point"
        elif tag_aeroway == "holding_position":
            role = "holding_position"
        elif tag_aeroway == "gate":
            role = "gate"
        elif tag_aeroway == "parking_position" or "parking_position" in ways_set:
            role = "parking_position"
        elif deg >= 3:
            role = "junction"
        elif "runway" in ways_set:
            role = "runway_node"
        elif ways_set & {"taxiway", "taxilane"}:
            role = "taxiway_node"
        else:
            role = tag_aeroway or "other"

        nodes.append({
            "node_id": nid,
            "lat": round(info["lat"], 7),
            "lon": round(info["lon"], 7),
            "node_role": role,
            "aeroway_tag": tag_aeroway,
            "ref": tags.get("ref"),
            "name": tags.get("name"),
            "degree": deg,
            "connected_ways": ", ".join(sorted(node_way_labels.get(nid, set()))),
        })

    df_nodes = pd.DataFrame(nodes)
    df_edges = pd.DataFrame(edges)
    df_nodes.to_csv(NODES_CSV, index=False, encoding="utf-8-sig")
    df_edges.to_csv(EDGES_CSV, index=False, encoding="utf-8-sig")

    print(f"Đã dựng đồ thị mặt đất Tân Sơn Nhất:")
    print(f"  - Tổng số Node: {len(df_nodes)}")
    print(f"  - Tổng số Edge: {len(df_edges)} (tổng chiều dài: {df_edges['length_m'].sum():,.1f} m)")
    print("\nPhân loại Node:")
    print(df_nodes["node_role"].value_counts().to_string())
    print("\nPhân loại Edge theo aeroway:")
    print(df_edges.groupby("aeroway")["length_m"].agg(["count", "sum"]).to_string())
    print(f"\nĐã lưu: {NODES_CSV}, {EDGES_CSV}")


if __name__ == "__main__":
    main()
