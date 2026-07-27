"""프로젝트 설정 + 모듈 레지스트리 — 하네스가 참조하는 단일 진실 공급원.

이 파일만 프로젝트에 맞게 고치면 된다. 나머지 파일(run.py / harness.tcl /
audit.py)은 프로젝트 비종속이다.

실제 프로젝트 예시는 examples/lenet5_registry.py 참고.
"""
import os

# ---------------------------------------------------------------------------
# 프로젝트 설정
# ---------------------------------------------------------------------------

#: 타깃 디바이스. `vivado -mode batch` 에서 `get_parts` 로 확인 가능.
PART = "xck26-sfvc784-2LV-c"

#: 합성 시 읽을 소스 glob (저장소 루트 기준).
#: 의존 모듈 목록을 따로 관리하지 않고 전부 읽은 뒤 -top 으로 고른다.
#: 덤으로 모든 파일이 매번 문법 검사를 받는다.
RTL_GLOBS = ["rtl/*.sv", "rtl/*.v"]

#: 기존 시뮬 실행 스크립트가 있는 디렉터리 (G3에서 재사용).
SIM_SCRIPT_DIR = "scripts"

#: 모듈 전용 OOC 제약이 있는 디렉터리.
XDC_DIR = "constraints"

#: 모듈 전용 xdc가 없을 때 쓰는 공통 제약.
DEFAULT_XDC = "verify/ooc_default.xdc"

# ---------------------------------------------------------------------------
# 모듈 레지스트리
# ---------------------------------------------------------------------------
# 각 항목:
#   sim  : 시뮬 실행 스크립트 파일명 (SIM_SCRIPT_DIR 기준). 없으면 None → G3 자동 SKIP
#   xdc  : OOC 제약 파일명 (XDC_DIR 기준). 없으면 None → DEFAULT_XDC 사용
#   impl : True면 --all 회귀에서 G5(place&route)까지 기본 수행. 큰 모듈만 True.
#
# 새 모듈을 만들면 여기에 한 줄 추가한다. 등록하지 않으면 회귀에서 빠진다.

MODULES = {
    # "my_module": dict(sim=None, xdc=None, impl=False),
    # "my_top":    dict(sim="run_my_top.tcl", xdc="my_top.xdc", impl=True),
}

# ---------------------------------------------------------------------------
# 게이트 정의 (보통 수정 불필요)
# ---------------------------------------------------------------------------

GATES = ["g0_lint", "g1_elab", "g2_rtl", "g3_sim", "g4_synth", "g5_impl"]

#: 기본 실행 게이트. g5_impl은 느려서 명시적으로 요청할 때만 돈다.
DEFAULT_GATES = ["g0_lint", "g1_elab", "g2_rtl", "g3_sim", "g4_synth"]


def autodiscover(root):
    """RTL 파일에서 모듈을 찾아 레지스트리 초안을 출력한다 (도입 시 1회용).

        python3 -c "import sys; sys.path.insert(0,'verify'); \
                    import registry; registry.autodiscover('.')"
    """
    import glob
    import re
    pat = re.compile(r"^\s*module\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)
    print("MODULES = {")
    for g in RTL_GLOBS:
        for f in sorted(glob.glob(os.path.join(root, g))):
            stem = os.path.splitext(os.path.basename(f))[0]
            text = open(f, encoding="utf-8", errors="replace").read()
            if stem not in pat.findall(text):
                continue              # 파일명과 같은 대표 모듈만 등록
            has_xdc = os.path.exists(os.path.join(root, XDC_DIR, stem + ".xdc"))
            xdc_val = '"%s.xdc"' % stem if has_xdc else "None"
            print('    "%s": dict(sim=None, xdc=%s, impl=False),' % (stem, xdc_val))
    print("}")
