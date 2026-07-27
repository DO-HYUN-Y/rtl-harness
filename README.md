# rtl-harness

RTL 프로젝트용 재사용 가능한 검증 게이트 하네스.
**합성/구현까지 가기 전에 오류를 미리 잡는다.**

Vivado 기반 SystemVerilog/Verilog 프로젝트에 `verify/` 디렉터리를 복사하고
`verify/registry.py` 하나만 고치면 바로 쓸 수 있다.

---

## 왜 필요한가

RTL 작업에서 가장 비싼 실패는 **늦게 발견되는 실패**다.
문법 오류를 place&route까지 끌고 가면 수십 분을 버린다.
latch가 하나 끼어들면 타이밍이 무너지는데, 합성 로그의 경고 수백 줄 사이에
묻혀서 아무도 안 본다.

이 하네스는 게이트를 단계로 나누고 **앞에서 실패하면 뒤를 건너뛴다.**

```
g0 문법(초) → g1 elaboration(초) → g2 latch검출(수십초)
   → g3 기능시뮬(분) → g4 합성+방법론(분) → g5 place&route(수십분)
```

---

## 빠른 시작

```bash
# 1. 프로젝트에 복사
cp -r verify/ /path/to/your-rtl-project/

# 2. 모듈 레지스트리 초안 자동 생성
cd /path/to/your-rtl-project
python3 -c "import sys; sys.path.insert(0,'verify'); \
            import registry; registry.autodiscover('.')"
#    출력된 MODULES = {...} 를 verify/registry.py 에 붙여넣는다

# 3. PART 를 타깃 디바이스로 수정 (verify/registry.py)

# 4. 실행
./verify/run.py my_module                                # 기본 게이트
./verify/run.py --all --gates g0_lint,g1_elab,g2_rtl     # 전 모듈 정적 회귀
./verify/run.py my_top --gates g5_impl                   # place&route까지
```

산출물은 `verify/artifacts/<module>/` 에 남는다.

---

## 게이트

| 게이트 | 하는 일 | 잡는 것 | 속도 |
|---|---|---|---|
| `g0_lint` | `xvlog -sv` 전체 소스 | 문법 오류 | 초 |
| `g1_elab` | `xelab` (스냅샷만, 실행 안 함) | 포트 미연결, 폭 불일치, 재귀 인스턴스 | 초 |
| `g2_rtl` | `synth_design -rtl` | **latch 추론, multi-driven, sensitivity list 누락** | 수십 초 |
| `g3_sim` | 기존 시뮬 스크립트 재사용 | 기능 오류 | 분 |
| `g4_synth` | `synth_design` + `report_methodology` + `report_qor_assessment` | 합성 규칙 위반, CRITICAL WARNING | 분 |
| `g5_impl` | opt/place/route + timing/DRC/CDC/power | 타이밍 위반, 라우팅 실패 | 수십 분 |

`g2_rtl`이 핵심이다. `synth_design -rtl`은 기술 매핑 없이 elaboration만 수행해서
**latch를 몇 초 만에** 잡는다. 전체 합성을 기다릴 필요가 없다.

---

## 설계: 툴 실행과 판정 정책의 분리

```
run.py            오케스트레이션 (어떤 모듈 × 어떤 게이트, fail-fast, 집계)
  ├─ harness.tcl      Vivado 실행 (G2/G4/G5). 판정하지 않고 로그/리포트만 생성
  ├─ <프로젝트 시뮬 스크립트>   기존 자산 재사용 (G3)
  └─ audit.py         판정 정책. 로그를 규칙에 대해 스캔해 PASS/FAIL 결정
registry.py       프로젝트 설정 + 모듈 레지스트리 (여기만 고치면 됨)
waivers.txt       허용된 경고
ooc_default.xdc   모듈 전용 제약이 없을 때 쓰는 공통 제약
```

**왜 분리했나**: 규칙을 바꿔도 툴을 다시 돌릴 필요가 없다.
`audit.py`만 고쳐서 기존 `artifacts/`에 재실행하면 즉시 재판정된다.

**메시지 ID 대신 텍스트 패턴으로 매칭한다.**
`[Synth 8-327]` 같은 ID는 Vivado 버전마다 바뀌지만 `"inferring latch"`는 안 바뀐다.

**의존성 목록을 관리하지 않는다.**
`harness.tcl`이 `RTL_GLOBS` 전체를 읽고 `-top`으로 고른다.
덤으로 모든 파일이 매 게이트마다 문법 검사를 받는다.

---

## 규칙 수정과 승격 절차

규칙은 `audit.py`의 `LOG_RULES`에만 있다. 각 항목은 `(이름, 정규식, 심각도)`.

- `FAIL` — 게이트 실패
- `WARN` — 기록만 하고 통과

기본값은 보수적이다. latch / multi-driven / sensitivity list 누락만 `FAIL`이고,
width mismatch 같은 흔한 항목은 `WARN`이다.

### WARN → FAIL 승격은 반드시 이 순서로

1. `--all`로 전 모듈 회귀를 돌려 현재 WARN을 **전부 수집**
2. 각 WARN이 실제 버그인지 검토
3. 버그가 아닌 것은 `waivers.txt`에 **사유 주석과 함께** 등록
4. 그 다음에 해당 규칙을 `FAIL`로 승격

이 순서를 건너뛰고 바로 승격하면 빌드가 전부 빨개지고, 결국 하네스를 꺼버리게 된다.
**끄게 되는 게이트는 없느니만 못하다.**

`waivers.txt` 형식:

```
# <gate> <정규식>
g4_synth  Width mismatch in assignment to 'debug_cnt'   # 의도된 절삭, 2026-07-27 검토
```

---

## AMD 공식 방법론과의 관계

`g4_synth` / `g5_impl`은 자체 규칙을 만드는 대신 **AMD 공식 진단 명령을 그대로
호출**하고 그 결과를 게이트로 감싼다.

- `report_methodology` — 공식 방법론 DRC
- `report_qor_assessment` / `report_qor_suggestions` — QoR 자동 진단
- `report_cdc`, `report_drc`, `report_power`

참고 문서:

- [UG949 UltraFast Design Methodology Guide](https://docs.amd.com/r/en-US/ug949-vivado-design-methodology)
- [UG901 Vivado Synthesis — Coding Guidelines](https://docs.amd.com/r/en-US/ug901-vivado-synthesis/Coding-Guidelines) / [Latches](https://docs.amd.com/r/en-US/ug901-vivado-synthesis/Latches)
- [UG906 Design Analysis — Report QoR Assessment](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis/Report-QoR-Assessment)
- [UG906 — Creating DRC and Methodology Waivers](https://docs.amd.com/r/en-US/ug906-vivado-design-analysis/Creating-DRC-and-Methodology-Waivers)

---

## 에이전트(Codex / Claude Code)와 함께 쓰기

`docs/AGENTS.md.example`을 프로젝트 루트에 `AGENTS.md`로 두면 Codex와 Claude Code가
읽는다. RTL 코딩 규칙과 "커밋 전에 게이트를 통과시킬 것"을 명시해두면
에이전트가 만든 RTL도 같은 기준을 통과하게 된다.

---

## 요구 사항

- AMD Vivado (2024.1 이상에서 확인, `vivado` / `xvlog` / `xelab` / `xsc` 필요)
- Python 3.8+

Vivado 설치 경로는 자동 탐색한다. `/usr/local/bin/vivado` 같은 래퍼 스크립트가
있어도 시뮬레이터 바이너리가 실제로 있는 설치 디렉터리를 찾아낸다.

---

## 예시

`examples/lenet5_registry.py` — LeNet-5 INT8 FPGA 가속기(Kria KV260) 프로젝트의
실제 레지스트리. 37개 모듈, DPI-C 골든 co-simulation 연동 예시.

---

## 아직 안 된 것

- SVA 프로토콜/펄스 체커 라이브러리
- X-propagation (`xelab -xprop`)
- 코드/기능 커버리지
- `report_methodology` 위반의 세부 규칙별 판정 (현재는 CRITICAL WARNING 단위)

---

## 라이선스

MIT
