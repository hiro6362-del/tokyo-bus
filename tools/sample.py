"""動作確認用に、葛西周辺だけのデータを data-sample/ に写す。"""
import json, math, os, shutil, sys
src, dst = sys.argv[1], sys.argv[2]
CENTER, R = (35.6405, 139.8566), 3000  # 葛西トラックターミナル付近から3km
stops = json.load(open(os.path.join(src, "stops.json"), encoding="utf-8"))
def dist(a, b, c, d):
    k = math.pi / 180; x = (d - b) * k * math.cos((a + c) / 2 * k); y = (c - a) * k
    return math.hypot(x, y) * 6371000
if os.path.exists(dst):
    shutil.rmtree(dst)
os.makedirs(os.path.join(dst, "s"))
for f in ("stops.json", "services.json"):
    shutil.copy(os.path.join(src, f), dst)
n = 0
for s in stops["s"]:
    p = os.path.join(src, "s", s[0] + ".json")
    if dist(*CENTER, s[3] / 1e5, s[4] / 1e5) <= R and os.path.exists(p):
        shutil.copy(p, os.path.join(dst, "s")); n += 1
print(f"sample: {n} stops", file=sys.stderr)
