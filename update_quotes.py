#!/usr/bin/env python3
"""국회도서관 '발언 빅데이터'(dataset.nanet.go.kr)에서 의원별 주요 발언을 앞뒤 문답과 함께 받아 quotes.js를 만듭니다.
실행: python3 update_quotes.py fetch 캐시폴더     (의원별 요청 약 12번, 한 번에 3개씩. 이미 받은 의원은 건너뜀)
      python3 update_quotes.py build 캐시폴더     (cand.json과 notes/*.json을 합쳐 quotes.js 저장)

받은 원문은 캐시폴더에만 두고 공개하지 않습니다. 공개하는 것은 짧은 발췌와 출처뿐입니다.
도서관 서버에 부담을 주지 않도록 매일 자동으로 돌리지 않습니다.
"""
import html, json, pathlib, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
BASE = "https://dataset.nanet.go.kr"
TOPICS = ["대법원장", "탄핵"]
RECENT, PER_TOPIC = 6, 2


def req(path, q, post=True):
    d = urllib.parse.urlencode(q)
    r = urllib.request.Request(BASE + path + ("" if post else "?" + d), d.encode() if post else None, {"User-Agent": "Mozilla/5.0"})
    for wait in (2, 8, 20, 0):
        try:
            with urllib.request.urlopen(r, timeout=40) as f:
                t = f.read().decode("utf-8")
            return json.loads(t) if post else t
        except (OSError, ValueError):
            if not wait:
                raise
            time.sleep(wait)


def load(name, var):
    return json.loads((HERE / name).read_text("utf-8")[len(f"window.{var}="):].rstrip().rstrip(";"))


def form(name, sid, word=""):
    q = {f"srchQList[0].{k}": v for k, v in dict(srchKey="", srchGb="auto", srchIdx="speaker", srchQ=name, srchDisp=name, srchCond="").items()}
    if word:
        q |= {f"srchQList[1].{k}": v for k, v in dict(srchKey="", srchGb="auto", srchIdx="content", srchQ=word, srchDisp=word, srchCond="AND").items()}
    return q | dict(orgId="NAM", _orgId="NAM", sort="date:desc", srchCond="AND", srchDisp=name, chkReSrchQ="N", pageNo="1",
                    tabGb="speaker", menuGb="detail", speaker=name, facetDaeNum="22", speakerId=sid)


def speakers(name):
    """이름으로 찾은 22대 국회의원의 발언자 번호 목록"""
    t = req("/speaker", dict(orgId="NAM", srchGb="auto", srchIdx="speaker", srchCond="AND", phraseSearch="Y", phraseField="speaker", pageNo=1,
                             searchWord=name, srchQ=name, srchDisp=name, speaker=name, searchType="speaker", tabGb="speaker"), post=False)
    out = []
    parts = re.split(r"selectSpeakerDetail\(", t)[1:]
    for p in parts:
        m = re.match(r"'(\d+)', *'[^']*', *'([^']*)'", p)
        if m and m[2] == name and "제22대" in p:
            out.append(m[1])
    return list(dict.fromkeys(out))


def seat(name, sid):
    t = req("/speaker/detail", form(name, sid) | {"srchGb": "auto", "searchType": "speaker"}, post=False)
    x = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    m = re.search(r"제22대 \(([^)]*)\)", x)
    return m[1] if m else ""


def meetings(name, sid, word=""):
    q = {k: v for k, v in (form(name, sid, word) | {"srchGb": "total"}).items() if v.strip()}
    return req("/speaker/detail/meetings", q).get("meetingList") or []


def contents(name, sid, conf):
    r = req("/speaker/detail/contents", form(name, sid) | {"srchGb": "auto", "searchType": " ", "conferNum": conf})
    rows = {}
    for key in ("speakerRelatedContentList", "relatedContentList", "speakerContentList"):
        for it in r.get(key) or []:
            rows[int(it["seq_no"])] = [int(it["seq_no"]), it["speaker"], it["speaker_id"], it["content"], it["agenda"]]
    return [rows[k] for k in sorted(rows)]


def one(m, cache, dup):
    f = cache / (m["id"] + ".json")
    if f.exists():
        return ""
    ids = speakers(m["n"])
    if len(ids) > 1 or m["n"] in dup:
        bare = lambda t: re.sub(r"\W", "", t.split(" ", 1)[-1])   # 시·도 이름은 통합으로 달라질 수 있어 뺀다
        ids = [i for i in ids if bare(seat(m["n"], i)) == bare(m["o"])]
    if len(ids) != 1:
        return f'{m["n"]} {m["o"]}: 발언자 {ids}'
    sid, pick = ids[0], {}
    for L, n in [(meetings(m["n"], sid), RECENT)] + [(meetings(m["n"], sid, w), PER_TOPIC) for w in TOPICS]:
        for x in L[:n]:
            pick[x["confer_num"]] = x
    out = [{"no": c, "d": x["meeting_date"], "t": x["meeting_title"], "k": x["class_code_nm"], "c": x["comm_name"], "rows": contents(m["n"], sid, c)}
           for c, x in pick.items()]
    f.write_text(json.dumps({"sid": sid, "meetings": out}, ensure_ascii=False), "utf-8")
    return ""


def fetch(cache):
    cache.mkdir(parents=True, exist_ok=True)
    ms = load("members.js", "MEMBERS")["members"]
    names = [m["n"] for m in ms]
    dup = {n for n in names if names.count(n) > 1}

    def run(m):
        try:
            return one(m, cache, dup)
        except Exception as e:
            return f'{m["n"]}: {e!r}'
    with ThreadPoolExecutor(3) as ex:
        for i, e in enumerate(ex.map(run, ms), 1):
            if e:
                print("문제", e, flush=True)
            if i % 50 == 0:
                print(i, flush=True)


SELF = re.compile("조희대|대법원장|사법부|탄핵")
DROP = re.compile("산회|개의하겠|의사일정|상정합니다|가결되었음|속기록|의사진행발언|자료 제출|자료제출|수고하셨습니다|질의해 주시기|발언해 주시기|질의 순서|정회하|속개|토론을 종결|의결하도록 하겠|이의 없으십니까|선포합니다")
MARK = re.compile("생각합니다|봅니다|해야 |합니다|아닙니까|않습니까|문제|우려|필요|바랍니다|촉구|요구")
ISSUE = {"탄핵·사법부": SELF, "검찰·수사": re.compile("검찰|공소청|중수청|보완수사|특검|경찰"), "물가·세금": re.compile("물가|세금|소득세|부가세|종부세|예산|재정|국채"),
         "집·전월세": re.compile("주택|전세|월세|부동산|임대"), "일자리·노동": re.compile("노동|일자리|고용|임금|산재|파업"), "연금·의료·돌봄": re.compile("연금|의료|병원|돌봄|장애인|복지|간호"),
         "아이·교육·청년": re.compile("교육|학교|학생|청년|보육|저출생|대학"), "범죄 피해·안전": re.compile("범죄|피해자|안전|재난|사기|스토킹|마약"),
         "소상공인·지역·농어촌": re.compile("소상공인|자영업|지방|농민|농업|어민|지역경제|균형발전"), "산업·과학": re.compile("반도체|인공지능|AI|산업|에너지|원전|과학|기업"),
         "외교·안보": re.compile("북한|외교|국방|군인|미국|중국|일본|통일|안보"), "언론·미디어": re.compile("방송|언론|KBS|MBC|허위조작|플랫폼")}


def tidy(t):
    """회의록의 화면 지시문과 의석 발언을 빼고 이어 쓴다"""
    t = re.sub(r"\((?:영상자료를|발언시간|마이크|전광판|◯|「|패널|자료를|웃음|장내)[^()]*(?:\([^()]*\)[^()]*)*\)", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def topic(t):
    c = {k: len(r.findall(t)) * (2 if k == "탄핵·사법부" else 1) for k, r in ISSUE.items()}
    k = max(c, key=c.get)
    return k if c[k] else "그 밖"


def candidates(D, n=6):
    """의원 한 명의 발언에서 의견이 드러난 대목을 고른다. 회의와 주제가 겹치지 않게 최근 것부터."""
    out = []
    for x in D["meetings"]:
        R = x["rows"]
        for i, (seq, sp, sid, text, agenda) in enumerate(R):
            t = tidy(text)
            if sid != D["sid"] or len(t) < 110 or DROP.search(t[:260]):
                continue
            k = topic(t)
            near = lambda j: [R[j][1], tidy(R[j][3])] if 0 <= j < len(R) and abs(R[j][0] - seq) == 1 and R[j][2] != sid else None
            sc = min(len(MARK.findall(t)), 5) + min(len(t), 500) / 150 + (4 if k == "탄핵·사법부" else 0) + (0 if k == "그 밖" else 2) + (2 if x["d"] >= "2026-09" else 0)
            out.append(dict(sc=sc, d=x["d"], t=x["t"], k=x["k"], c=x["c"], no=x["no"], seq=seq, tp=k, a=agenda, x=t, b=near(i - 1), f=near(i + 1)))
    out.sort(key=lambda o: -o["sc"])
    pick, met, tps = [], {}, {}
    for o in out:
        if met.get(o["no"], 0) >= 2 or tps.get(o["tp"], 0) >= (2 if o["tp"] == "탄핵·사법부" else 1 if o["tp"] == "그 밖" else 2):
            continue
        met[o["no"]] = met.get(o["no"], 0) + 1
        tps[o["tp"]] = tps.get(o["tp"], 0) + 1
        pick.append(o)
        if len(pick) == n:
            break
    return pick


def build(cache):
    """cand.json(고른 후보)과 notes/*.json(사람이나 AI가 쓴 맥락·해석)을 합쳐 quotes.js를 만든다"""
    cand = json.loads((cache / "cand.json").read_text("utf-8"))
    by = {}
    for f in sorted((cache / "notes").glob("*.json")):
        for n in json.loads(f.read_text("utf-8")):
            q = []
            for z in n["q"]:
                o = cand[n["id"]][z["i"]]
                if z["x"] not in o["x"]:
                    sys.exit(f'중단: 인용문이 원문과 다릅니다. {n["id"]} {z["x"][:40]}')
                tail = lambda b: b and [b[0], ("… " + b[1][-160:]) if len(b[1]) > 160 else b[1]]
                head = lambda b: b and [b[0], b[1][:160] + (" …" if len(b[1]) > 160 else "")]
                a = re.sub(r"\(의안번호 \d+\)", "", re.sub(r"^\d+\.\s*", "", o["a"].strip()))
                a = re.split(r"(?<=[가-힣)])\s*\d+\.\s", a)[0]
                t = re.sub(r"^제22대 국회 (제\d+회) (?:제\S+차 )?", "", o["t"]).replace("[임시]", "").strip()
                q.append({"d": o["d"], "t": t, "tp": z.get("tp") or o["tp"], "a": a[:110] + ("…" if len(a) > 110 else ""), "x": z["x"],
                          "b": tail(o["b"]), "f": head(o["f"]), "c": z["c"], "r": z["r"]})
            q.sort(key=lambda o: (o["tp"] != "대법원장 탄핵·거취", o["tp"] != "사법부·재판"))
            by[n["id"]] = {"g": n["g"], "q": q, "n": n["n"]}
    asof = max(x["d"] for v in by.values() for x in v["q"])
    out = {"asOf": time.strftime("%Y-%m-%d"), "last": asof, "by": dict(sorted(by.items()))}
    (HERE / "quotes.js").write_text("window.QUOTES=" + json.dumps(out, ensure_ascii=False).replace('}, "', '},\n"') + ";\n", "utf-8")
    print(len(by), "명", sum(len(v["q"]) for v in by.values()), "건, 가장 최근 발언", asof)


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1]](pathlib.Path(sys.argv[2]))
