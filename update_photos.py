#!/usr/bin/env python3
"""열린국회정보(국회의원 정보 통합 API)가 알려 주는 사진을 받아 photos/<의원코드>.jpg로 줄여 저장합니다. macOS의 sips를 씁니다.
실행: python3 update_photos.py     (이미 있는 사진은 건너뜀. 의원이 바뀌었을 때 실행)
사진 출처: 국회, 공공누리 제1유형. 크기만 줄이고 내용은 고치지 않습니다.
"""
import json, pathlib, subprocess, tempfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from update_votes import HERE, call

OUT = HERE / "photos"


def one(m):
    f = OUT / (m["id"] + ".jpg")
    if f.exists():
        return ""
    try:
        r = [r for r in call("ALLNAMEMBER", NAAS_NM=m["n"]) if r["NAAS_CD"] == m["id"]]
        if not r or not r[0].get("NAAS_PIC"):
            return f'{m["n"]}: 사진 주소 없음'
        with urllib.request.urlopen(urllib.request.Request(r[0]["NAAS_PIC"], headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as x:
            b = x.read()
        with tempfile.NamedTemporaryFile() as t:
            t.write(b), t.flush()
            p = subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "72", "--resampleWidth", "240", t.name, "--out", str(f)], capture_output=True, text=True)
        return "" if f.exists() else f'{m["n"]}: {p.stderr[:120]}'
    except Exception as e:
        return f'{m["n"]}: {e!r}'


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    ms = json.loads((HERE / "members.js").read_text("utf-8")[len("window.MEMBERS="):].rstrip().rstrip(";"))["members"]
    with ThreadPoolExecutor(3) as ex:
        for e in ex.map(one, ms):
            if e:
                print(e, flush=True)
    print("사진", len(list(OUT.glob("*.jpg"))), "/", len(ms))
