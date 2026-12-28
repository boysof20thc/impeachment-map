#!/usr/bin/env python3
"""대표발의 법안과 국회 발언 전체 자료를 집계해 profile.js(의원별 활동 성향)를 만듭니다.
실행: python3 update_profile.py          (인증키 불필요, 약 33MB를 내려받음)

모든 의원에게 같은 규칙을 적용하며 사람이 개별 평가를 넣지 않습니다. 규칙은 classify()에 있습니다.
"""
import datetime, io, json, pathlib, re, statistics, sys, urllib.parse, urllib.request, zipfile, time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from xml.etree.ElementTree import iterparse

HERE = pathlib.Path(__file__).resolve().parent
FULL = "https://open.assembly.go.kr/portal/infs/list/download.do"   # 포털이 제공하는 전체 자료 파일
BILLS, SPEECHES = "OK7XM1000938DS17215", "O3VTTM0010223D15681"
MIN_BILLS = 10       # 이보다 적으면 성향 설명을 붙이지 않는다
CATS = ["민생·복지", "경제·산업", "행정·사법·안보", "정치·권력기관"]
RULING = {"더불어민주당", "조국혁신당", "진보당", "기본소득당", "사회민주당"}   # 탄핵소추안을 함께 낸 5당
OPPOSITION = {"국민의힘", "개혁신당"}

POLITICS = re.compile(
    r"특별검사|특검|탄핵|공직선거|선거관리|정당법|정치자금|^국회|국회의원의|국민소환|국민투표|헌법개정|개헌|헌법재판소|법원조직법|"
    r"검찰|공소청|중대범죄수사청|고위공직자범죄수사처|감사원법|계엄|사면법|내란|정부조직법|국가정보원|"
    r"^방송법|방송통신위원회의|방송미디어통신위원회의|방송문화진흥회법|한국교육방송공사법|한국방송공사법|"
    r"인사청문회법|국정감사 및 조사|대통령 등의 경호|대통령기록물|전직대통령|대통령직 인수|재의요구|집회 및 시위에 관한 법률")
# 정치어가 들어가지만 피해 주민·소상공인 지원처럼 성격이 다른 법
NOT_POLITICS = re.compile(r"피해.{0,8}지원")
BY_COMMITTEE = [
    (0, "보건복지|환경노동|교육위원회|농림축산식품|국토교통|성평등가족|여성가족|문화체육관광|산불|여객기참사|기후위기"),
    (1, "정무위원회|재정경제기획|기획재정|산업통상자원|과학기술정보방송통신|대미투자|초광역권"),
    (2, "행정안전|법제사법|국방|외교통일|정보위원회|국회운영"),
    (3, "정치개혁"),
]


# 생활 현안과 사법 현안. 법률안 이름에 아래 낱말이 있으면 센다. 한 법안이 여러 현안에 들어갈 수 있다.
ISSUES = [
    ("물가·세금", r"소득세|부가가치세|종합부동산세|상속세|법인세|개별소비세|교통ㆍ에너지ㆍ환경세|조세특례|지방세|관세법|물가|농수산물 유통|석유 및 석유대체연료|서민의 금융생활|이자제한|대부업"),
    ("집·전월세", r"주택|임대차|전세사기|부동산|주거|공인중개사|노후계획도시|빈집"),
    ("일자리·노동", r"근로|노동|고용|산업안전|산업재해|최저임금|중대재해|임금채권|직업능력|직업안정|퇴직급여"),
    ("연금·의료·돌봄", r"국민연금|기초연금|건강보험|의료|간호|약사법|노인|장기요양|장애인|돌봄|치매|국민기초생활|사회서비스|긴급복지"),
    ("아이·교육·청년", r"아동|영유아|유아교육|저출산|모자보건|초ㆍ중등교육|고등교육|교육기본|지방교육|학교|학자금|청년|청소년|한부모"),
    ("범죄 피해·안전", r"스토킹|성폭력|성범죄|가정폭력|전기통신금융사기|범죄피해|재난|소방|도로교통법|마약|학대|실종|교통안전|화재"),
    ("소상공인·지역·농어촌", r"소상공인|자영업|중소기업|전통시장|지역사랑상품권|가맹사업|대리점|인구감소|지방자치분권|균형발전|농업|농어|농지|농촌|축산|수산업|어업|양곡|어촌"),
    ("사법·수사", r"법원|헌법재판소|형사소송법|검찰|공소청|중대범죄수사청|^형법|고위공직자범죄수사처|특별검사|변호사법|법관|민사소송법"),
]
ISSUES = [(n, re.compile(p)) for n, p in ISSUES]


def classify(name, committee):
    if POLITICS.search(name) and not NOT_POLITICS.search(name):
        return 3
    return next((c for c, pat in BY_COMMITTEE if re.search(pat, committee)), None)


def law_name(name):
    return re.sub(r"\s*(?:일부개정|전부개정|폐지)?법률안.*$", "", name).strip()


def sheet(inf_id):
    """전체 자료 ZIP 안의 XLSX를 행 단위로 읽는다(표준 라이브러리만 사용)."""
    form = urllib.parse.urlencode({"infId": inf_id, "infSeq": 1, "schChkInfaId": inf_id}).encode()
    for wait in (15, 45, 90, 0):  # 국회 서버가 가끔 응답하지 않아 다시 시도한다
        try:
            with urllib.request.urlopen(urllib.request.Request(FULL, form, {"User-Agent": "Mozilla/5.0"}), timeout=180) as r:
                outer = zipfile.ZipFile(io.BytesIO(r.read()))
            break
        except (OSError, zipfile.BadZipFile):
            if not wait:
                raise
            time.sleep(wait)
    book = zipfile.ZipFile(io.BytesIO(outer.read(outer.namelist()[0])))
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    shared = []
    if "xl/sharedStrings.xml" in book.namelist():
        for _, el in iterparse(book.open("xl/sharedStrings.xml")):
            if el.tag == ns + "si":
                shared.append("".join(t.text or "" for t in el.iter(ns + "t")))
                el.clear()
    head = None
    part = next(n for n in book.namelist() if n.startswith("xl/worksheets/sheet"))
    for _, el in iterparse(book.open(part)):
        if el.tag != ns + "row":
            continue
        row = {}
        for i, c in enumerate(el.iter(ns + "c")):
            ref = re.match(r"[A-Z]+", c.get("r") or "")
            col = i
            if ref:
                col = 0
                for ch in ref[0]:
                    col = col * 26 + ord(ch) - 64
                col -= 1
            v = c.find(ns + "v")
            text = (v.text or "") if v is not None else "".join(t.text or "" for t in c.iter(ns + "t"))
            row[col] = shared[int(text)] if c.get("t") == "s" and text else text
        el.clear()
        if head is None:
            head = row
        else:
            yield {h: row.get(i, "") for i, h in head.items()}


def seconds(t):
    p = [int(x) for x in t.split(":")] if re.fullmatch(r"\d+:\d+:\d+", t) else [0, 0, 0]
    return p[0] * 3600 + p[1] * 60 + p[2]


def venue(title):
    if "무제한토론" in title:
        return "무제한토론"
    if "본회의" in title:
        return "본회의"
    if "국정감사" in title or "국정조사" in title:
        return "국정감사·조사"
    m = re.search(r"차 (\S*위원회)", title)
    return m[1] if m else "기타 회의"


def main():
    members = json.loads((HERE / "members.js").read_text("utf-8")[len("window.MEMBERS="):].rstrip().rstrip(";"))["members"]
    count = Counter(m["n"] for m in members)
    by_name = {m["n"]: m for m in members if count[m["n"]] == 1}   # 동명이인은 자료로 구분되지 않아 제외
    party = {n: m["p"] for n, m in by_name.items()}
    party |= {m["n"]: m["p"] for m in members if len({x["p"] for x in members if x["n"] == m["n"]}) == 1}
    camp = lambda n: "A" if party.get(n) in RULING else "B" if party.get(n) in OPPOSITION else None

    with ThreadPoolExecutor(2) as ex:
        fb = ex.submit(lambda: [b for b in sheet(BILLS) if b["대수"] == "22"])
        fs = ex.submit(lambda: [s for s in sheet(SPEECHES) if s["대수"] == "22"])
        bills, speeches = fb.result(), fs.result()
    if len(bills) < 20000 or len(speeches) < 20000:
        sys.exit(f"중단: 법안 {len(bills)}건, 발언 {len(speeches)}건. 자료가 비정상이라 기존 파일을 유지합니다.")

    # 회부 전이라 위원회가 빈 법안은 같은 법의 다른 개정안이 가장 많이 간 위원회로 채운다
    usual = defaultdict(Counter)
    for b in bills:
        if b["소관위원회"]:
            usual[law_name(b["법률안명"])][b["소관위원회"]] += 1
    prof = {m["id"]: {"n": 0, "c": [0] * 4, "u": 0, "x": 0, "xn": 0, "e": [[], [], [], []], "k": 0, "s": 0, "v": Counter(), "i": [[0, []] for _ in ISSUES]} for m in members}
    whole = Counter()
    for b in sorted(bills, key=lambda b: b["제안일"], reverse=True):
        law = law_name(b["법률안명"])
        com = b["소관위원회"] or (usual[law].most_common(1)[0][0] if usual[law] else "")
        cat = classify(b["법률안명"], com)
        leads = [x.strip() for x in b["대표발의자"].split(",")]
        whole[cat] += 1
        for lead in leads:
            m = by_name.get(lead)
            if not m:
                continue
            p = prof[m["id"]]
            p["n"] += 1
            for (_, pat), slot in zip(ISSUES, p["i"]):
                if pat.search(b["법률안명"]):
                    slot[0] += 1
                    if len(slot[1]) < 2 and law not in [e[0] for e in slot[1]]:
                        slot[1].append([law, b["제안일"], b["의안번호"]])
            if cat is None:
                p["u"] += 1
            else:
                p["c"][cat] += 1
                if len(p["e"][cat]) < 3 and law not in [e[0] for e in p["e"][cat]]:
                    p["e"][cat].append([law, b["제안일"], b["의안번호"]])
            if camp(lead):
                p["xn"] += 1
                others = {camp(x.strip()) for x in b["공동발의자"].split(",") + leads} - {None, camp(lead)}
                p["x"] += bool(others)

    seen = set()
    who = re.compile(r"(?:^| / )\s*([가-힣]{2,5}) (?:위원|의원|위원장|위원장대리|위원장직무대리|소위원장|간사)\(")
    for s in speeches:
        key = (s["회의일자"], s["회의제목"], s["발언자"], s["재생시간"])
        if key in seen:
            continue
        seen.add(key)
        names = {n for n in who.findall(s["발언자"]) if n in by_name}
        for n in names:
            p = prof[by_name[n]["id"]]
            p["k"] += 1
            p["v"][venue(s["회의제목"])] += 1
            if len(names) == 1:
                p["s"] += seconds(s["재생시간"])

    q = lambda xs: [round(v, 1) for v in statistics.quantiles(xs, n=4)]
    enough = [p for p in prof.values() if sum(p["c"]) >= MIN_BILLS]
    share = lambda p, c: 100 * p["c"][c] / sum(p["c"])
    quart = {"c": [q([share(p, c) for p in enough]) for c in range(4)],
             "x": q([100 * p["x"] / p["xn"] for p in enough if p["xn"] >= MIN_BILLS])}
    twins = {m["id"] for m in members if count[m["n"]] > 1}
    out = {"asOf": datetime.date.today().isoformat(), "cats": CATS, "issues": [n for n, _ in ISSUES], "min": MIN_BILLS, "q": quart,
           "total": {"bills": len(bills), "speeches": len(seen), "used": len(enough)},
           "by": {i: {**p, "v": p["v"].most_common(4)} for i, p in prof.items() if i not in twins}}
    (HERE / "profile.js").write_text("window.PROFILE=" + json.dumps(out, ensure_ascii=False).replace('}, "', '},\n"') + ";\n", "utf-8")
    print(f"법안 {len(bills)}건(분류 {[whole[i] for i in range(4)]}, 미분류 {whole[None]}) · 발언 {len(seen)}건 · 성향 계산 {len(enough)}/{len(members)}명")
    print("사분위", quart)
    for k, (n, _) in enumerate(ISSUES):
        L = [p["i"][k][0] for p in prof.values()]
        print(n, "합계", sum(L), "사분위", q(L), "최대", max(L))


if __name__ == "__main__":
    main()
