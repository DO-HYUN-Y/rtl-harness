#!/usr/bin/env python3
"""게이트 산출물 판정기 — 툴 실행과 분리된 '정책' 레이어.

로그/리포트를 파싱해 규칙에 걸리면 실패시킨다. Vivado 메시지 ID는 버전마다
바뀌므로 ID가 아니라 텍스트 패턴으로 매칭한다.

사용:  audit.py <module> <gate> <artifact_dir>
종료코드 0=PASS, 1=FAIL
"""
import os
import re
import sys

# ---------------------------------------------------------------------------
# 규칙: (이름, 정규식, 심각도)
#   FAIL = 게이트 실패        WARN = 기록만 하고 통과
# 새 규칙을 추가하거나 WARN->FAIL 승격은 여기서만 한다.
# ---------------------------------------------------------------------------
LOG_RULES = {
    "g0_lint": [
        ("syntax error",        r"^ERROR:",                                  "FAIL"),
    ],
    "g1_elab": [
        ("elaboration error",   r"^ERROR:",                                  "FAIL"),
    ],
    "g2_rtl": [
        ("latch 추론",          r"inferring latch",                          "FAIL"),
        ("multi-driven net",    r"multi-driven net|Multiple driver",         "FAIL"),
        ("sensitivity list 누락", r"not in the sensitivity list",            "FAIL"),
        ("합성 에러",           r"^ERROR:",                                  "FAIL"),
        ("width mismatch",      r"[Ww]idth mismatch",                        "WARN"),
        ("unconnected port",    r"unconnected port",                         "WARN"),
    ],
    "g3_sim": [
        ("시뮬 에러",           r"^ERROR:|Fatal:|\$fatal|UVM_FATAL",         "FAIL"),
        ("assertion 실패",      r"Assertion .*(failed|FAILED)",              "FAIL"),
    ],
    "g4_synth": [
        ("latch 추론",          r"inferring latch",                          "FAIL"),
        ("multi-driven net",    r"multi-driven net|Multiple driver",         "FAIL"),
        ("합성 에러",           r"^ERROR:",                                  "FAIL"),
        ("CRITICAL WARNING",    r"^CRITICAL WARNING:",                       "FAIL"),
    ],
    "g5_impl": [
        ("구현 에러",           r"^ERROR:",                                  "FAIL"),
        ("CRITICAL WARNING",    r"^CRITICAL WARNING:",                       "FAIL"),
    ],
}

# 시뮬 게이트는 PASS 마커가 반드시 있어야 한다 (조용한 실패 방지)
SIM_PASS_MARKER = re.compile(r"TEST PASSED|_PASS\b", re.IGNORECASE)


def load_waivers(root):
    """verify/waivers.txt — 한 줄에 '<gate> <정규식>' 형식. #은 주석."""
    path = os.path.join(root, "verify", "waivers.txt")
    out = []
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) == 2:
                out.append((parts[0], re.compile(parts[1])))
    return out


def scan(path, rules, waivers, gate):
    """로그를 규칙에 대해 스캔. (fails, warns) 반환."""
    fails, warns = [], []
    if not os.path.exists(path):
        return [("산출물 없음", path)], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\n")
            for name, pat, sev in rules:
                if not re.search(pat, line):
                    continue
                if any(g == gate and w.search(line) for g, w in waivers):
                    continue          # waiver 적용
                entry = (name, f"{os.path.basename(path)}:{lineno}: {line[:160]}")
                (fails if sev == "FAIL" else warns).append(entry)
    return fails, warns


def check_timing(art_dir):
    """STA 리포트에서 WNS/WHS를 뽑아 음수면 실패."""
    out = []
    for fn in os.listdir(art_dir):
        if not fn.endswith("_timing.rpt"):
            continue
        txt = open(os.path.join(art_dir, fn), encoding="utf-8",
                   errors="replace").read()
        for label, key in (("setup(WNS)", "WNS"), ("hold(WHS)", "WHS")):
            m = re.search(key + r"\(ns\).*?\n.*?(-?\d+\.\d+)", txt, re.S)
            if m:
                val = float(m.group(1))
                if val < 0:
                    out.append((f"{label} 위반", f"{fn}: {key}={val} ns"))
    return out


def main():
    if len(sys.argv) != 4:
        print("usage: audit.py <module> <gate> <artifact_dir>", file=sys.stderr)
        return 2
    module, gate, art_dir = sys.argv[1:4]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    waivers = load_waivers(root)
    rules = LOG_RULES.get(gate, [])

    log = os.path.join(art_dir, f"{gate}.log")
    fails, warns = scan(log, rules, waivers, gate)

    # 시뮬 게이트: PASS 마커 필수
    if gate == "g3_sim" and os.path.exists(log):
        txt = open(log, encoding="utf-8", errors="replace").read()
        if not SIM_PASS_MARKER.search(txt):
            fails.append(("PASS 마커 없음",
                          "시뮬이 조용히 끝났거나 실패 — TEST PASSED 미검출"))

    # 구현 게이트: 타이밍 부호 확인
    if gate == "g5_impl":
        fails += check_timing(art_dir)

    tag = f"[{module}/{gate}]"
    for name, detail in warns:
        print(f"{tag} WARN  {name}: {detail}")
    for name, detail in fails:
        print(f"{tag} FAIL  {name}: {detail}")

    if fails:
        print(f"{tag} ==> FAIL ({len(fails)} 건, warn {len(warns)})")
        return 1
    print(f"{tag} ==> PASS (warn {len(warns)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
