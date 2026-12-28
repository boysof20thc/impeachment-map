#!/usr/bin/env python3
"""열린국회정보에 공개된 의원실 전화, 이메일, 사무실 호수로 contacts.js를 만듭니다. 인증키가 필요 없습니다.
실행: python3 update_contacts.py     (생년월일, 보좌진 이름 등 다른 정보는 저장하지 않음)
"""
import datetime, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from update_votes import HERE, call


def main():
    members = json.loads((HERE / "members.js").read_text("utf-8")[len("window.MEMBERS="):].rstrip().rstrip(";"))["members"]
    ids = {m["id"] for m in members}
    with ThreadPoolExecutor(6) as ex:
        rows = [r for L in ex.map(lambda n: call("nwvrqwxyaytdsfvhu", HG_NM=n), sorted({m["n"] for m in members})) for r in L]
    by = {}
    for r in rows:
        if r["MONA_CD"] not in ids:
            continue
        tel, mail = (r["TEL_NO"] or "").strip(), (r["E_MAIL"] or "").strip()
        room = re.search(r"\d+호", r["ASSEM_ADDR"] or "")
        by[r["MONA_CD"]] = [tel if re.fullmatch(r"0\d{1,2}-\d{3,4}-\d{4}", tel) else "",
                            mail if re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", mail) else "", room[0] if room else ""]
    if len(by) < 280:
        sys.exit(f"중단: 연락처 {len(by)}명. 기존 파일을 유지합니다.")
    out = {"asOf": datetime.date.today().isoformat(), "by": dict(sorted(by.items()))}
    (HERE / "contacts.js").write_text("window.CONTACTS=" + json.dumps(out, ensure_ascii=False).replace('], "', '],\n"') + ";\n", "utf-8")
    print(f"{len(by)}명, 전화 {sum(bool(v[0]) for v in by.values())}, 이메일 {sum(bool(v[1]) for v in by.values())}, 호수 {sum(bool(v[2]) for v in by.values())}")


if __name__ == "__main__":
    main()
