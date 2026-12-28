# 대법원장 탄핵소추 발의 지도

조희대 대법원장 탄핵소추안(의안번호 2223781)을 공동발의한 국회의원을 선거구 지도에 표시하고, 의원별 최근 국회 발언 기록을 원본 링크와 함께 보여 주는 페이지입니다.

- 탄핵 표결은 무기명 투표였습니다. 이 지도는 찬반이 아니라 **공동발의 여부**를 표시합니다.
- 발언 기록은 공식 자료에서 받은 최근 일부이며 전체 발언이 아닙니다.
- 잘못된 정보는 Issues에 근거 링크와 함께 알려 주세요.

## 자동 갱신

매일 오전 6시 17분(한국 시간) 무렵 GitHub Actions가 의원 명부와 발언 기록을 받아 사이트를 다시 올립니다. 받은 자료가 비정상이면 중단하고 기존 사이트를 유지합니다.

열린국회정보 인증키가 있으면 저장소의 Settings → Secrets and variables → Actions에 `ASSEMBLY_API_KEY`로 등록합니다. 파일에는 적지 않습니다.

## 자료 출처와 이용 조건

| 자료 | 출처 | 조건 |
|---|---|---|
| 의원 명부, 발언영상, 회의록 | [열린국회정보](https://open.assembly.go.kr) | 출처표시 |
| 공동발의자 명단 | [의안정보시스템](https://likms.assembly.go.kr/bill/bi/billDetailPage.do?billId=PRC_ADB4D5A011E64ABD97922FD2700F9B) | 2026년 12월 28일 확인 |
| 행정동 경계 | 통계청 SGIS, [admdongkor](https://github.com/vuski/admdongkor) | 공공누리 제1유형, CC BY 4.0 |
| 선거구역 | [위키백과](https://ko.wikipedia.org/wiki/대한민국의_국회의원_선거구_목록) | CC BY-SA 4.0 |
| 북한 윤곽 | Natural Earth | 퍼블릭 도메인 |

`districts.js`는 위 경계와 선거구역 자료를 합치고 단순화한 가공물입니다. 법적 경계 확인에는 쓸 수 없습니다.
