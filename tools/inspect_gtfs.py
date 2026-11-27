"""GTFSフォルダの中身(ファイル・行数・先頭行)を書き出す確認用スクリプト。"""
import csv, os, sys
d, source = sys.argv[1], sys.argv[2]
print("取得元:", source)
for name in sorted(os.listdir(d)):
    p = os.path.join(d, name)
    with open(p, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    print(f"\n== {name} ({len(rows)-1}行)")
    for r in rows[:4]:
        print(",".join(r)[:300])
