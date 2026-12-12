# Python 의존성 지도 (다시 만든 버전)

오픈소스소프트웨어 팀 프로젝트. Python 파일 여러 개가 연결된 프로젝트에서 코드를 고칠 때
**어떤 파일이 영향을 받고, 어떤 테스트부터 돌려야 하는지**를 근거와 함께 보여 준다.
결과는 인터넷 없이 브라우저로 여는 HTML 파일 하나다.

## 빠른 시작 (Requests 예제)

```sh
scripts/requests-demo.sh      # Requests 받기 → 테스트별 실행 기록 → 지도 생성
open out/requests-map.html
```

다른 프로젝트:

```sh
python pymap/collect.py 프로젝트폴더 -o records.json     # 그 프로젝트의 환경에서 (pytest, pytest-cov 필요)
python -m pymap 프로젝트폴더 -r records.json -o map.html  # 이 도구의 환경에서
```

## 무엇을 하고, 무엇을 하지 않나

| 단계 | 하는 일 | 코드를 실행하나 |
|---|---|---|
| `pymap/analyzer.py` | AST로 import·함수·클래스와 줄 위치를 읽고 파일 사이 연결을 만든다 | 아니요 (읽기만) |
| `pymap/collect.py` | 사용자가 직접, 대상 프로젝트의 테스트를 Coverage.py로 돌려 “어떤 테스트가 어떤 줄을 실행했나”를 기록. 파일마다 SHA-256도 저장 | 예, 사용자가 명시적으로 |
| `pymap/evidence.py` | 기록과 현재 소스를 대조. **경로와 SHA-256이 같은 파일의 기록만** 근거로 씀 | 아니요 |
| `pymap/build.py` + `assets/` | 그래프 배치를 계산하고 Cytoscape.js 화면과 데이터를 HTML 하나로 묶음 | 아니요 |

추천 테스트는 **과거 실행 기록**이다. 그 줄을 실행한 적이 있다는 뜻이지, 수정 후 실패를 잡는다는 보장은 아니다.
그래서 화면은 추천 결과 바로 옆에 “마지막엔 전체 테스트를 돌리라”는 안내를 둔다.

## 쓰는 오픈소스

| 오픈소스 | 맡은 일 | 라이선스 |
|---|---|---|
| Python `ast` | 소스를 실행하지 않고 구문 트리로 읽기 | PSF License |
| NetworkX 3.7 | 그래프 구조, 초기 배치(Kamada–Kawai, spring) | BSD-3-Clause |
| NumPy, SciPy | NetworkX 배치 계산에 필요 | BSD-3-Clause |
| Coverage.py (+ pytest-cov) | 테스트별 실행 줄 기록 (`--cov-context=test`) | Apache-2.0 / MIT |
| Cytoscape.js 3.35.1 | 브라우저 그래프: 드래그, 화살표·이름표 따라오기, 숨김 후 위치 유지 | MIT (`pymap/vendor/cytoscape-LICENSE.txt`) |

Cytoscape.js는 HTML 안에 그대로 넣어 배포하므로 MIT 고지(저작권 표시와 허가 문구)를 함께 둔다.
대상 프로젝트(예: Requests, Apache-2.0)의 코드는 이 저장소에 넣지 않고, 스크립트가 받아 온다.

## 테스트

```sh
.venv/bin/python -m pytest -q
```
