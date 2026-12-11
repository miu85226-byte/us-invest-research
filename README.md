# 미국 ETF AI 가상투자 연구실

무료 GitHub Actions + GitHub Pages 기반의 **공개 순방향 가상투자 연구실**입니다. 실제 증권주문, 계좌 접속, 수익 보장, AI 자체 재학습 기능은 없습니다.

## 작동 구조

- **M**: VOO 100%, 시장 기준
- **S**: 주식·초단기국채·채권·금, 추세 하락 시 주식 축소
- **B**: 미국·해외·채권 분산 + 상대 모멘텀 섹터 1개
- **G**: 6개월 모멘텀 상위 3개 섹터, 하락 추세에서 SGOV 확대
- **V**: 재무제표 시점별 데이터 부족으로 연구 대기, 매매하지 않음

각 모델 가상자금 1,000만 원이며 실제 입금은 필요하지 않습니다. 최초 데이터 수집일의 **다음 미국장 거래일**부터 가상 결과를 기록합니다. 기존 기록은 재실행해도 과거 일자를 소급해서 추가하지 않습니다.

## GitHub에서 실행

[Actions](https://github.com/miu85226-byte/us-invest-research/actions)의 **US paper research and mobile report**에서 실행 기록을 확인합니다. 최초 소스 업로드 후 자동 푸시 실행이 등록되고, 정기 실행은 매주 미국장 월~금의 종가가 끝난 뒤 한국시간 화~토 오전에 시도합니다. 실행 시간은 GitHub가 지연할 수 있습니다.

**스마트폰 웹사이트 공개:** GitHub 저장소 **Settings → Pages → Build and deployment → Source → GitHub Actions**를 활성화해야 합니다. 게시 후 주소는 보통 `https://miu85226-byte.github.io/us-invest-research/` 이지만 실제 Pages 배포 성공 전에 정상 주소로 단정하지 않습니다.

## 데이터

- `data/anchor.json`: 최초 가격수집 기준일, 이후 거래일부터 순방향 기록
- `data/market.json`: 관측 당시 가격 및 환율 원장, 데이터 수정 감지
- `data/forward.json`: 포트폴리오 보유수량·리밸런싱·매일 평가액
- `data/report.json`: 비교 수익률·최대낙폭·변동성
- `data/events.json`: 미국 연준·BLS 공개 RSS 및 출처
- `data/status.json`: 최근 수집 성공/실패 상태

**중요:** 자동조회는 무료 비공식 yfinance에 의존하므로 연결 실패·접근 제한·과거 가격 조정 문제가 생길 수 있습니다. 종가와 배당 조정종가를 구분해 기록하지만 **조정종가 기반 평가액은 실제 체결가능 가격이 아닙니다**. 가상 거래비용은 거래금액의 0.1%이며 실제 매매세금·환전 스프레드 등은 제외됩니다. 과거 Yahoo 수정가격이 발견되면 보관하되, 이에 따른 수익률 왜곡 가능성을 별도 점검해야 합니다.

이 저장소는 공개이므로 실제 증권계좌, 실투자액, 비밀번호나 API 키를 업로드하지 마세요.

## 로컬 실행
```sh
python -m pip install -r requirements.txt
python -m py_compile research.py
python research.py
python -m http.server 8000 --directory public
```

실제 투자 전에 재현 가능한 백테스트, 순방향 실적, 실거래 호가 및 기업 공시 데이터 검증이 추가로 필요합니다.
