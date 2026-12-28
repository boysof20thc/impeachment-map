#!/usr/bin/env python3
"""열린국회정보에서 주요 법안의 의원별 표결을 받아 votes.js를 만듭니다. 인증키가 필요 없습니다.
실행: python3 update_votes.py     (이미 받은 표결은 건너뜀. 처음에는 요청이 약 4,500번이라 몇 분 걸림)

표결은 끝난 기록이라 매일 받지 않습니다. BILLS에 법안을 추가했거나 의원이 바뀌었을 때 실행하세요.
"""
import datetime, json, pathlib, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
API = "https://open.assembly.go.kr/portal/openapi/"
# 의안번호. 화면에 쓰는 이름과 설명은 issues.js에 있습니다.
BILLS = ["2216843", "2216845", "2214935", "2217594", "2220257",
         "2209191", "2211251", "2211924", "2211639", "2216964", "2223414", "2223417", "2221032", "2203263", "2203286"]
CODE = {"찬성": "y", "반대": "n", "기권": "a", "불참": "x"}


def call(service, **q):
    url = API + service + "?" + urllib.parse.urlencode({"Type": "json", "pIndex": 1, "pSize": 5, **q})
    for wait in (3, 10, 30, 0):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                d = json.loads(r.read())
            if service in d:
                return d[service][1]["row"]
            if d.get("RESULT", {}).get("CODE") == "INFO-200":   # 해당 자료 없음
                return []
            raise OSError(str(d)[:200])
        except (OSError, ValueError):
            if not wait:
                raise
            time.sleep(wait)


def main():
    members = json.loads((HERE / "members.js").read_text("utf-8")[len("window.MEMBERS="):].rstrip().rstrip(";"))["members"]
    ids, names = {m["id"] for m in members}, sorted({m["n"] for m in members})
    f = HERE / "votes.js"
    old = json.loads(f.read_text("utf-8")[len("window.VOTES="):].rstrip().rstrip(";")) if f.exists() else {"bills": {}, "by": {}, "names": []}
    by, bills = old["by"], old["bills"]
    with ThreadPoolExecutor(6) as ex:
        for no in BILLS:
            b = call("ncocpgfiaoituanbr", AGE=22, BILL_NO=no)[0]
            todo = [n for n in names if no not in bills or n not in old["names"]]
            rows = [r for L in ex.map(lambda n: call("nojepdqqaweusdfbi", AGE=22, BILL_ID=b["BILL_ID"], HG_NM=n), todo) for r in L]
            for r in rows:
                if r["MONA_CD"] in ids and r["BILL_NO"] == no:
                    by.setdefault(r["MONA_CD"], {})[no] = CODE[r["RESULT_VOTE_MOD"]]
            bills[no] = {"name": b["BILL_NAME"], "d": b["PROC_DT"], "id": b["BILL_ID"],
                         "t": [int(b[k] or 0) for k in ("YES_TCNT", "NO_TCNT", "BLANK_TCNT")]}
            got = [sum(v.get(no) == c for v in by.values()) for c in "ynax"]
            print(no, b["BILL_NAME"][:30], "공식 찬/반/기권", bills[no]["t"], "현직 찬/반/기권/불참", got, flush=True)
            if any(g > t for g, t in zip(got, bills[no]["t"])):
                sys.exit("중단: 현직 의원 집계가 공식 집계보다 많습니다.")
    out = {"asOf": datetime.date.today().isoformat(), "bills": {n: bills[n] for n in BILLS}, "names": names,
           "by": {i: {n: v[n] for n in BILLS if n in v} for i, v in sorted(by.items()) if i in ids}}
    f.write_text("window.VOTES=" + json.dumps(out, ensure_ascii=False).replace('}, "', '},\n"') + ";\n", "utf-8")


if __name__ == "__main__":
    main()
