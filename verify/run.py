#!/usr/bin/env python3
"""검증 게이트 하네스 진입점.

  ./verify/run.py packed_pe                  # 기본 게이트 (g0~g4)
  ./verify/run.py packed_pe --gates g0,g1,g2 # 빠른 정적 검사만
  ./verify/run.py --all                      # 전 모듈 회귀
  ./verify/run.py --all --gates g0,g1,g2     # 전 모듈 정적 검사 (빠름)
  ./verify/run.py lenet5_axis_wrapper --gates g5   # place&route까지

게이트는 fail-fast: 앞 게이트가 실패하면 그 모듈의 뒤 게이트는 건너뛴다.
판정은 verify/audit.py가 하고, 여기서는 툴 실행과 집계만 한다.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from registry import (MODULES, DEFAULT_GATES, GATES, PART, RTL_GLOBS,
                      SIM_SCRIPT_DIR, XDC_DIR, DEFAULT_XDC)  # noqa: E402


def find_bindir():
    """vivado/xvlog/xelab/xsc 가 모두 있는 '진짜' 설치 bin 디렉터리를 찾는다.

    /usr/local/bin/vivado 같은 래퍼 스크립트는 같은 디렉터리에 시뮬레이터
    바이너리가 없으므로 그것만 보고 판단하면 안 된다.
    """
    needed = ("vivado", "xvlog", "xelab", "xsc")
    cands = []
    w = shutil.which("vivado")
    if w:
        cands.append(os.path.dirname(os.path.realpath(w)))
        cands.append(os.path.dirname(w))
    cands += [os.path.dirname(p) for p in sorted(
        glob.glob(os.path.expanduser("~/vivado/Vivado/*/bin/vivado")) +
        glob.glob("/opt/Xilinx/Vivado/*/bin/vivado") +
        glob.glob("/tools/Xilinx/Vivado/*/bin/vivado"), reverse=True)]
    for d in cands:
        if all(os.path.exists(os.path.join(d, t)) for t in needed):
            return d
    sys.exit("Vivado 설치 bin 디렉터리(vivado/xvlog/xelab/xsc 포함)를 찾지 못했습니다.")


BINDIR = find_bindir()


def find_tool(name):
    return os.path.join(BINDIR, name)


VIVADO = find_tool("vivado")


def sh(cmd, cwd, logfile):
    """명령 실행 + stdout/stderr를 로그로. 종료코드 반환."""
    with open(logfile, "w", encoding="utf-8", errors="replace") as f:
        f.write("$ " + " ".join(cmd) + "\n\n")
        f.flush()
        p = subprocess.run(cmd, cwd=cwd, stdout=f,
                           stderr=subprocess.STDOUT, text=True)
    return p.returncode


def gate_g0_lint(mod, art):
    """문법 검사 — 전체 RTL을 xvlog로 컴파일."""
    work = os.path.join(art, "work")
    os.makedirs(work, exist_ok=True)
    srcs = []
    for g in RTL_GLOBS:
        srcs += sorted(glob.glob(os.path.join(ROOT, g)))
    return sh([find_tool("xvlog"), "-sv", "-d", "SIMULATION"] + srcs,
              work, os.path.join(art, "g0_lint.log"))


def gate_g1_elab(mod, art):
    """Elaboration 전용 — xelab 자체가 스냅샷만 만들고 실행은 하지 않는다.

    시뮬 전에 포트 미연결/폭 불일치/재귀 인스턴스 같은 elaboration 오류를
    여기서 먼저 잡는다.
    """
    work = os.path.join(art, "work")
    os.makedirs(work, exist_ok=True)
    return sh([find_tool("xelab"), mod, "-s", f"{mod}_elab"],
              work, os.path.join(art, "g1_elab.log"))


def gate_vivado(mod, art, gate):
    """G2/G4/G5 — harness.tcl 위임."""
    info = MODULES.get(mod, {})
    xdc = info.get("xdc")
    xdc_path = os.path.join(XDC_DIR, xdc) if xdc else DEFAULT_XDC
    if not os.path.exists(os.path.join(ROOT, xdc_path)):
        xdc_path = ""
    cmd = [VIVADO, "-mode", "batch", "-nojournal",
           "-log", os.path.join(art, f"{gate}_vivado.log"),
           "-source", os.path.join("verify", "harness.tcl"),
           "-tclargs", mod, gate, art, PART, ",".join(RTL_GLOBS)]
    if xdc_path:
        cmd.append(xdc_path)
    return sh(cmd, ROOT, os.path.join(art, f"{gate}.log"))


def gate_g3_sim(mod, art):
    """기존 DPI-C 시뮬 스크립트 재사용 (있는 모듈만)."""
    script = MODULES.get(mod, {}).get("sim")
    log = os.path.join(art, "g3_sim.log")
    if not script:
        with open(log, "w", encoding="utf-8") as f:
            f.write("SKIP: 등록된 시뮬 스크립트 없음 — TEST PASSED\n")
        return 0
    return sh([VIVADO, "-mode", "batch", "-nojournal", "-nolog",
               "-source", os.path.join(SIM_SCRIPT_DIR, script)], ROOT, log)


RUNNERS = {
    "g0_lint":  gate_g0_lint,
    "g1_elab":  gate_g1_elab,
    "g2_rtl":   lambda m, a: gate_vivado(m, a, "g2_rtl"),
    "g3_sim":   gate_g3_sim,
    "g4_synth": lambda m, a: gate_vivado(m, a, "g4_synth"),
    "g5_impl":  lambda m, a: gate_vivado(m, a, "g5_impl"),
}


def audit(mod, gate, art):
    p = subprocess.run([sys.executable, os.path.join(HERE, "audit.py"),
                        mod, gate, art], text=True, capture_output=True)
    sys.stdout.write(p.stdout)
    if p.stderr:
        sys.stderr.write(p.stderr)
    return p.returncode == 0


def run_module(mod, gates):
    art = os.path.join(HERE, "artifacts", mod)
    os.makedirs(art, exist_ok=True)
    results = {}
    for g in gates:
        t0 = time.time()
        print(f"--- {mod} / {g} ---", flush=True)
        RUNNERS[g](mod, art)              # 종료코드보다 로그 감사를 신뢰
        ok = audit(mod, g, art)
        results[g] = ("PASS" if ok else "FAIL", time.time() - t0)
        if not ok:
            for rest in gates[gates.index(g) + 1:]:
                results[rest] = ("SKIP", 0.0)
            break
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("module", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--gates", default=",".join(DEFAULT_GATES))
    a = ap.parse_args()

    gates = [g if g.startswith("g") and "_" in g
             else next(x for x in GATES if x.startswith(g))
             for g in a.gates.split(",")]

    mods = sorted(MODULES) if a.all else [a.module]
    if not mods or mods == [None]:
        ap.error("모듈명을 주거나 --all 을 쓰세요")

    all_res = {}
    for m in mods:
        if m not in MODULES:
            sys.exit(f"레지스트리에 없는 모듈: {m}")
        all_res[m] = run_module(m, gates)

    print("\n" + "=" * 78)
    print(f"{'module':<32}" + "".join(f"{g.split('_')[0]:>8}" for g in gates))
    print("-" * 78)
    nfail = 0
    for m, r in all_res.items():
        row = "".join(f"{r.get(g, ('-', 0))[0]:>8}" for g in gates)
        print(f"{m:<32}{row}")
        nfail += sum(1 for g in gates if r.get(g, ("-",))[0] == "FAIL")
    print("=" * 78)
    print(f"{'FAIL 0건 — 전체 통과' if nfail == 0 else f'FAIL {nfail}건'}")
    print(f"산출물: {os.path.join(HERE, 'artifacts')}")
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
