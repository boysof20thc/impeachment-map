#!/usr/bin/env python3
"""국회를 통과한 법률안을 집계해 laws.js(연도별 수, 표결 양상)와 lawlist.js(현 정부 출범 뒤 통과한 법 목록)를 만듭니다.
실행: python3 update_laws.py [풀이.json]     (인증키 불필요)

열린국회정보의 전체 자료 파일 세 개를 씁니다. '법률안 심사 및 처리(의안검색)', '본회의 처리안건_법률안', '국회의원 본회의 표결정보'.
풀이.json은 {"의안번호": ["한 문장", "분야"]} 형식입니다. 이미 있는 풀이는 그대로 두고, 새로 통과한 법은 풀이 없이 실립니다.
"""
import datetime, json, pathlib, sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from update_profile import sheet

HERE = pathlib.Path(__file__).resolve().parent
BILLS, TALLY, VOTES = "O4K6HM0012064I15889", "OQ68B8001071ZB13418", "OPR1MQ000998LC12535"
SINCE = "2025-06-04"            # 현 정부 출범일. 민주당이 여당이 된 날
FIRST_YEAR = 2005
FEW = 11                        # 국민의힘 투표자가 이 수 이하(의석의 약 10%)면 '대부분 불참'
GOVS = [("노무현", "2003-02-25"), ("이명박", "2008-02-25"), ("박근혜", "2013-02-25"),
        ("문재인", "2017-05-10"), ("윤석열", "2022-05-10"), ("이재명", SINCE)]


def load(name):
    f = HERE / name
    if not f.exists():
        return {}
    s = f.read_text("utf-8")
    return json.loads(s[s.index("=") + 1:].rstrip().rstrip(";"))


def kind(y, n, a):
    """국민의힘 표결 양상. 0 과반 찬성, 1 과반 반대, 2 갈림, 3 대부분 불참"""
    t = y + n + a
    return 3 if t <= FEW else 0 if y > t / 2 else 1 if n > t / 2 else 2


def passed(rows):
    return [r for r in rows if r["본회의심의결과"] in ("원안가결", "수정가결")]


def main():
    text = {r[0]: (r[4], r[5]) for r in load("lawlist.js").get("list", []) if r[4]}
    if len(sys.argv) > 1:
        text.update({k: tuple(v) for k, v in json.loads(pathlib.Path(sys.argv[1]).read_text("utf-8")).items()})
    with ThreadPoolExecutor(3) as ex:
        a, b, c = ex.map(lambda i: list(sheet(i)), (BILLS, TALLY, VOTES))
    ok = passed(a)
    now = sorted((r for r in ok if r["의결일"] >= SINCE), key=lambda r: (r["의결일"], r["의안번호"]))
    ids = {r["의안번호"] for r in now}
    tally = {r["의안번호"]: r for r in b if r["대수"] == "22" and r["의안번호"] in ids}
    ppp, link = defaultdict(Counter), {}
    for r in c:
        if r["대"] == "22" and r["의안번호"] in ids:
            link[r["의안번호"]] = r["의안링크"].split("billId=")[-1]
            if r["정당"] == "국민의힘":
                ppp[r["의안번호"]][r["표결결과"]] += 1
    if len(now) < 1189 or len(tally) < len(now) * .98 or len(link) < len(now) * .98:
        sys.exit(f"중단: 받은 자료가 모자랍니다. 통과 {len(now)}, 집계 {len(tally)}, 의원별 {len(link)}")
    rows = []
    for r in now:
        no = r["의안번호"]
        t, p = tally.get(no, {}), ppp[no]
        q = [p["찬성"], p["반대"], p["기권"]]
        rows.append([no, link.get(no, ""), r["의안명(한글)"].strip(), r["의결일"], *text.get(no, ("", "")),
                     q, [int(t.get(k) or 0) for k in ("찬성", "반대", "기권")], kind(*q), int(r["본회의심의결과"] == "수정가결")])
    today = max(r["의결일"] for r in now)
    days = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(SINCE)).days
    govs = []
    for name, start in GOVS:
        end = str(datetime.date.fromisoformat(start) + datetime.timedelta(days))
        govs.append([name, start, end, sum(start <= r["의결일"] <= end for r in ok)])
    py, iy = Counter(r["의결일"][:4] for r in ok), Counter(r["제안일"][:4] for r in a)
    by_day = defaultdict(set)
    for r in rows:
        by_day[r[3]].add(r[8])
    out = {"asOf": datetime.date.today().isoformat(), "last": today, "since": SINCE, "days": days, "total": len(rows),
           "years": [[y, py[str(y)], iy[str(y)]] for y in range(FIRST_YEAR, int(today[:4]) + 1)],
           "govs": govs, "kinds": [sum(r[8] == k for r in rows) for k in range(4)],
           "at700": rows[699][3],
           "awayDays": sum(v == {3} for v in by_day.values()), "days_n": len(by_day),
           "amended": sum(r[9] for r in rows), "awayAll": sum(r[8] == 3 and by_day[r[3]] == {3} for r in rows)}
    (HERE / "laws.js").write_text("window.LAWS=" + json.dumps(out, ensure_ascii=False) + ";\n", "utf-8")
    (HERE / "lawlist.js").write_text('window.LAWLIST={"list":[\n' + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]};\n", "utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "years"}, ensure_ascii=False), "풀이 없음", sum(not r[4] for r in rows))


if __name__ == "__main__":
    main()
