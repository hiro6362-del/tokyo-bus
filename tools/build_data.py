"""都営バスGTFS-JPを、アプリが読む小さなJSONに分ける。

使い方: python3 tools/build_data.py <GTFSフォルダ> <出力フォルダ>

出力:
  stops.json     バス停(親)とのりば(子)の一覧。現在地から近いのりばを探すのに使う。
  services.json  運行日(どの日にどのダイヤが走るか)。
  s/<親ID>.json  そのバス停の各のりばから出る全便と、その便がこの先止まるバス停。
"""
import csv, json, os, sys, unicodedata
from collections import defaultdict

src, out = sys.argv[1], sys.argv[2]


def rows(name):
    with open(os.path.join(src, name), encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def nfkc(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def minutes(t):
    h, m, *_ = t.split(":")
    return int(h) * 60 + int(m)


# --- バス停 ---
kana = {}
try:
    for r in rows("translations.txt"):
        if r["table_name"] == "stops" and r["field_name"] == "stop_name" and r["language"] == "ja-Hrkt":
            kana[r["record_id"] or r["field_value"]] = r["translation"]
except FileNotFoundError:
    pass

parents, poles = {}, []
for r in rows("stops.txt"):
    lat, lon = float(r["stop_lat"]), float(r["stop_lon"])
    if r.get("location_type") == "1":
        parents[r["stop_id"]] = {"name": nfkc(r["stop_name"]), "lat": lat, "lon": lon}
    else:
        poles.append((r["stop_id"], r.get("parent_station") or r["stop_id"].split("-")[0], lat, lon, r.get("platform_code") or ""))
for pid, parent, lat, lon, _ in poles:  # 親がないのりばに備える
    parents.setdefault(parent, {"name": "", "lat": lat, "lon": lon})
pole_parent = {p[0]: p[1] for p in poles}
pole_kana = {}
for pid, parent, *_ in poles:
    if pid in kana:
        pole_kana.setdefault(parent, kana[pid])

pidx = {pid: i for i, pid in enumerate(sorted(parents))}
plist = sorted(parents)
stops_json = {
    # s: [親ID, 名前, よみ, 緯度*1e5, 経度*1e5]
    "s": [[p, parents[p]["name"], pole_kana.get(p, kana.get(p, "")), round(parents[p]["lat"] * 1e5), round(parents[p]["lon"] * 1e5)] for p in plist],
    # p: [親の番号, のりば番号, 緯度*1e5, 経度*1e5]
    "p": [[pidx[parent], pid.split("-", 1)[1] if "-" in pid else "", round(lat * 1e5), round(lon * 1e5)] for pid, parent, lat, lon, _ in poles],
}

# --- 運行日 ---
services = {"c": {}, "x": defaultdict(dict)}
for r in rows("calendar.txt"):
    services["c"][r["service_id"]] = ["".join(r[d] for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")), r["start_date"], r["end_date"]]
try:
    for r in rows("calendar_dates.txt"):
        services["x"][r["date"]][r["service_id"]] = int(r["exception_type"])
except FileNotFoundError:
    pass
feed = next(rows("feed_info.txt"), {})
services["v"] = feed.get("feed_version", "")

# --- 便 ---
route_name = {r["route_id"]: nfkc(r["route_short_name"] or r["route_long_name"]) for r in rows("routes.txt")}
trips = {r["trip_id"]: (route_name.get(r["route_id"], ""), nfkc(r["trip_headsign"]), r["service_id"]) for r in rows("trips.txt")}

st = defaultdict(list)
for r in rows("stop_times.txt"):
    st[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], minutes(r["departure_time"] or r["arrival_time"]), nfkc(r.get("stop_headsign")), r.get("pickup_type") == "1"))

# 親ごとに: ルート名・行き先・ダイヤ・停車パターンの表と、のりばごとの発車リスト
per = defaultdict(lambda: {"r": {}, "h": {}, "v": {}, "p": {}, "u": {}, "poles": defaultdict(list)})
UPSTREAM = 15  # 遅れ計算用に、手前の何停留所ぶんの時刻を持つか


def ix(table, key):
    if key not in table:
        table[key] = len(table)
    return table[key]


for tid, seq in st.items():
    if tid not in trips:
        continue
    rname, thead, sid = trips[tid]
    seq.sort()
    for i in range(len(seq) - 1):
        _, pole, t, shead, nopick = seq[i]
        if nopick:
            continue
        parent = pole_parent.get(pole, pole.split("-")[0])
        d = per[parent]
        downstream = []
        seen = {parent}
        for _, p2, t2, _, _ in seq[i + 1:]:
            par2 = pole_parent.get(p2, p2.split("-")[0])
            if par2 in seen:
                continue
            seen.add(par2)
            downstream.append((pidx[par2], t2 - t))
        if not downstream:
            continue
        key = tuple(x[0] for x in downstream)
        if key not in d["p"]:
            d["p"][key] = (len(d["p"]), downstream)
        pole_no = pole.split("-", 1)[1] if "-" in pole else ""
        # 手前の停留所と、そこを何分前に出るか(正確な値。リアルタイム位置から遅れを出すのに使う)
        upstream = []
        seen_u = {parent}
        for _, p0, t0, _, _ in reversed(seq[:i]):
            par0 = pole_parent.get(p0, p0.split("-")[0])
            if par0 in seen_u:
                continue
            seen_u.add(par0)
            upstream.append((pidx[par0], t - t0))
            if len(upstream) >= UPSTREAM:
                break
        ukey = tuple(upstream)
        if ukey not in d["u"]:
            d["u"][ukey] = len(d["u"])
        d["poles"][pole_no].append([t, ix(d["r"], rname), ix(d["h"], shead or thead), ix(d["v"], sid), d["p"][key][0], d["u"][ukey], tid])

os.makedirs(os.path.join(out, "s"), exist_ok=True)
with open(os.path.join(out, "stops.json"), "w", encoding="utf-8") as f:
    json.dump(stops_json, f, ensure_ascii=False, separators=(",", ":"))
with open(os.path.join(out, "services.json"), "w", encoding="utf-8") as f:
    json.dump(services, f, ensure_ascii=False, separators=(",", ":"))
for parent, d in per.items():
    pats = [None] * len(d["p"])
    for _, (n, downstream) in d["p"].items():
        # [バス停番号, 何分後, バス停番号, 何分後, ...] を平らに
        pats[n] = [v for pair in downstream for v in pair]
    obj = {
        "r": list(d["r"]), "h": list(d["h"]), "v": list(d["v"]), "p": pats,
        # u: 手前の停留所 [バス停番号, 何分前, ...] (近い順)
        "u": [[v for pair in k for v in pair] for k, _ in sorted(d["u"].items(), key=lambda x: x[1])],
        # のりば番号 -> [[発車分, ルート, 行き先, ダイヤ, パターン, 手前パターン, trip_id], ...] (発車分の順)
        "d": {k: sorted(v) for k, v in sorted(d["poles"].items())},
    }
    with open(os.path.join(out, "s", parent + ".json"), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
print(f"バス停 {len(parents)} / のりば {len(poles)} / 便 {len(trips)} / 出力ファイル {len(per)}", file=sys.stderr)
