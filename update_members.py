#!/usr/bin/env python3
"""열린국회정보 의원 명부로 members.js를 갱신합니다.
인증키가 필요 없습니다.  실행: python3 update_members.py
"""
import datetime, json, pathlib, sys, time, urllib.parse, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROSTER = "https://open.assembly.go.kr/portal/assm/search/searchAssmMemberSch.do"


def get(url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, body, {"User-Agent": "Mozilla/5.0"})
    for wait in (15, 45, 90, 0):  # 국회 서버가 가끔 응답하지 않아 다시 시도한다
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except OSError:
            if not wait:
                raise
            time.sleep(wait)


def main():
    roster = json.loads(get(ROSTER, {"unitCd": "100022", "rows": 400, "page": 1}))["data"]
    f = HERE / "members.js"
    old = json.loads(f.read_text("utf-8")[len("window.MEMBERS="):].rstrip().rstrip(";"))
    # 발의자 명단은 2026-12-09 제출로 확정된 자료라 다시 받지 않고 의원 고유번호로 이어 쓴다
    sponsors = {m["id"]: m["n"] for m in old["members"] if m["s"]} | old.get("goneSponsors", {})
    if len(roster) < 250 or len(sponsors) != 180:
        sys.exit(f"중단: 명부 {len(roster)}명, 발의자 {len(sponsors)}명. 기존 파일을 유지합니다.")
    members = []
    for x in roster:
        link = x["linkUrl"] or ""
        members.append({
            "id": x["monaCd"], "n": x["hgNm"], "h": x["hjNm"], "p": x["polyNm"], "o": x["origNm"].strip(),
            "l": x["eleGbnNm"] == "지역구", "r": x["reeleGbnNm"], "c": x["cmitNm"] or "",
            "u": link if link.startswith("https://www.assembly.go.kr/") else "", "s": int(x["monaCd"] in sponsors),
        })
    out = {"asOf": datetime.date.today().isoformat(),
           "goneSponsors": {i: n for i, n in sponsors.items() if i not in {m["id"] for m in members}}, "members": members}
    f.write_text("window.MEMBERS=" + json.dumps(out, ensure_ascii=False).replace("}, {", "},\n{") + ";\n", "utf-8")
    print(f"의원 {len(members)}명, 공동발의 {sum(m['s'] for m in members)}명, 명부에 없는 발의자 {out['goneSponsors']}")


if __name__ == "__main__":
    main()
