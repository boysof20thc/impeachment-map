#!/usr/bin/env python3
"""열린국회정보 Open API에서 의원별 국회 발언 기록을 받아 speeches.js를 갱신합니다.
실행: python3 update_speeches.py          (전체, 3분 안팎)
      python3 update_speeches.py 한준호   (이름을 적으면 그 의원만)

인증키 없이도 견본 키 한도(조회당 5건)로 작동하며, 실행할 때마다 이전 기록에 합쳐집니다.
키를 받으면 ~/.config/assembly_api_key 파일에 키만 저장하세요. 이 폴더나 웹 페이지에는 넣지 마세요.
발언 전문은 API가 제공하지 않아 회의명, 질의·답변 상대, 영상과 회의록 링크만 담습니다.
"""
import datetime, json, os, pathlib, re, sys, time, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
API = "https://open.assembly.go.kr/portal/openapi/"
SPEECH, PLENARY, COMMITTEE = "npeslxqbanwkimebr", "nzbyfwhwaoanttzje", "ncwgseseafwbuheph"
KEYFILE = pathlib.Path.home() / ".config/assembly_api_key"
KEY = os.environ.get("ASSEMBLY_API_KEY") or (KEYFILE.read_text().strip() if KEYFILE.exists() else "")
KEEP = 20            # 의원당 보관할 최대 발언 수
PARTY = r"\((?:더불어민주당|국민의힘|조국혁신당|진보당|개혁신당|기본소득당|사회민주당|무소속)\)"


def call(service, **params):
    """행 목록을 돌려준다. 결과 없음은 [], 통신·서버 오류는 예외."""
    q = {"Type": "json", "pIndex": 1, "pSize": 60 if KEY else 5, **params}
    if KEY:
        q["KEY"] = KEY
    for attempt in range(3):
        try:
            req = urllib.request.Request(API + service + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                d = json.loads(r.read().decode("utf-8"))
            if service in d:
                return d[service][1]["row"]
            code = d.get("RESULT", {}).get("CODE", "")
            if code == "INFO-200":
                return []
            raise RuntimeError(code or "알 수 없는 응답")
        except Exception as e:
            if attempt == 2:
                # 주소에 키가 들어 있으므로 예외 원문 대신 종류만 남긴다
                raise RuntimeError(f"{service}: {type(e).__name__} {e if isinstance(e, RuntimeError) else ''}") from None
            time.sleep(1.5 * (attempt + 1))


def parse(row, name):
    """발언자 칸에서 해당 의원의 몫과 나머지 상대를 나눈다. 의원 본인이 아니면 None."""
    parts = [re.sub(r"\s+", " ", p).strip() for p in row["ESSENTIAL_PERSON"].split(" / ")]
    own = re.compile(re.escape(name) + r" (?:(?:위원|의원|위원장|위원장대리|위원장직무대리|소위원장|간사)" + PARTY + r"|국회의장|국회부의장|부의장(?:" + PARTY + r")?|장관\([^)]*\)|국무총리)\s*(.*)$")
    acts, others = [], []
    for p in parts:
        m = own.match(p)
        if m:
            acts.append(m[1])
        else:
            others.append(re.sub(r"\s+(?:답변|발언|질의|인사|보고|설명)$", "", p))
    if not acts:
        return None
    title = re.sub(r"\s+", " ", row["TITLE"]).strip()
    url = (row["LINK_URL"] or "").replace("http://", "https://", 1)
    if not re.match(r"https://w3\.assembly\.go\.kr/", url):
        return None
    return {"d": row["TAKING_DATE"], "t": title, "a": ", ".join(dict.fromkeys(a for a in acts if a)) or "발언",
            "w": others[:6], "m": row["REC_TIME"], "v": url, "s": [row["CT2"], row["CT3"]]}


def member_speeches(job):
    m, twins = job
    base = {"CT1": 22, "TAKING_DATE": "20"}
    if twins:   # 동명이인은 혼자만 속한 위원회의 회의로 한정한다
        shared = {c for t in twins for c in t["c"].split(", ")}
        queries = [{"ESSENTIAL_PERSON": m["n"] + " 위원", "TITLE": c} for c in m["c"].split(", ") if c and c not in shared]
    else:
        queries = [{"ESSENTIAL_PERSON": m["n"] + r} for r in (" 위원", " 의원")]
    out, rows = {}, []
    try:
        for q in queries:
            rows += call(SPEECH, **base, **q)
        # 최근 30일 발언이 안 잡히면 장관 등 다른 직함으로 나온 기록도 찾는다
        recent = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        if not twins and not any(r["TAKING_DATE"] >= recent and parse(r, m["n"]) for r in rows):
            rows += call(SPEECH, **base, ESSENTIAL_PERSON=m["n"] + " ")   # 의장·장관 겸직
        if m["n"] == "조정식":
            rows += call(SPEECH, **base, ESSENTIAL_PERSON="조정식 국회의장")
    except RuntimeError as e:
        return m["id"], None, str(e)
    for r in rows:
        p = parse(r, m["n"])
        if p:
            out[p["v"]] = p
    return m["id"], list(out.values()), None


def minutes_pdf(meeting):
    """(날짜, 회의 제목, 회기, 차수)에 맞는 회의록 PDF 주소. 확실히 일치할 때만 돌려준다."""
    date, title, sess, dgr = meeting
    if "국정감사" in title or not dgr.isdigit():
        return meeting, ""
    name = re.search(r"차 (\S*(?:본회의|위원회|특별위원회))", title)
    if not name or "소위원회" in title:
        return meeting, ""
    want = re.compile(rf"제{int(sess)}회 제{int(dgr)}차 ")
    try:
        if name[1] == "본회의":
            rows = call(PLENARY, DAE_NUM=22, CONF_DATE=date)
        else:
            rows = call(COMMITTEE, DAE_NUM=22, CONF_DATE=date, COMM_NAME=name[1])
    except RuntimeError:
        return meeting, ""
    for r in rows:
        url = r.get("PDF_LINK_URL") or ""
        if r["CONF_DATE"] == date and want.search(r["TITLE"]) and "소위원회" not in r["TITLE"] and url.startswith("https://record.assembly.go.kr/"):
            return meeting, url
    return meeting, ""


def load(name, prefix):
    f = HERE / name
    return json.loads(f.read_text("utf-8")[len(prefix):].rstrip().rstrip(";")) if f.exists() else {}


def main():
    members = load("members.js", "window.MEMBERS=")["members"]
    old = load("speeches.js", "window.SPEECHES=").get("by", {})
    dup = {n for n, c in Counter(m["n"] for m in members).items() if c > 1}
    jobs = [(m, [t for t in members if t["n"] == m["n"] and t["id"] != m["id"]] if m["n"] in dup else []) for m in members]
    only = set(sys.argv[1:])
    if only:
        jobs = [j for j in jobs if j[0]["n"] in only]
        if not jobs:
            sys.exit("명부에 없는 이름입니다.")
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(member_speeches, jobs))
    failed = [(i, e) for i, s, e in results if s is None]
    if len(failed) > len(jobs) * 0.1:
        sys.exit(f"중단: {len(failed)}명 조회 실패({failed[0][1]}). 기존 파일을 유지합니다.")
    by = {m["id"]: old.get(m["id"], []) for m in members}
    for mid, new, _ in results:
        merged = {s["v"]: s for s in old.get(mid, [])}
        for s in new or []:
            s["p"] = merged.get(s["v"], {}).get("p", "")
            merged[s["v"]] = s
        by[mid] = sorted(merged.values(), key=lambda s: (s["d"], int((re.search(r"no=(\d+)", s["v"]) or [0, 0])[1])), reverse=True)[:KEEP]
    need = {(s["d"], s["t"], *s["s"]) for i, _, _ in results for s in by[i] if not s["p"]}
    with ThreadPoolExecutor(4) as ex:
        pdf = dict(ex.map(minutes_pdf, need))
    for v in by.values():
        for s in v:
            s["p"] = s["p"] or pdf.get((s["d"], s["t"], *s["s"]), "")
    out = {"asOf": datetime.date.today().isoformat(), "by": by}
    (HERE / "speeches.js").write_text("window.SPEECHES=" + json.dumps(out, ensure_ascii=False).replace('], "', '],\n"') + ";\n", "utf-8")
    allv = [s for v in by.values() for s in v]
    print(f"{'인증키' if KEY else '견본 키'} 사용 · 발언 {len(allv)}건 · 기록 있는 의원 {sum(bool(v) for v in by.values())}/{len(members)}명 · 회의록 PDF 연결 {sum(bool(s['p']) for s in allv)}건 · 조회 실패 {len(failed)}명")
    names = {m["id"]: m["n"] for m in members}
    print("기록 없음:", ", ".join(names[i] for i, v in by.items() if not v) or "없음")


if __name__ == "__main__":
    main()
