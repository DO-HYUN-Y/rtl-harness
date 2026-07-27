"""예시 레지스트리 — LeNet-5 INT8 FPGA 가속기 (AMD Kria KV260).

37개 모듈, DPI-C 골든 co-simulation 연동. verify/registry.py 로 복사해 쓴다.
"""
import os

PART = "xck26-sfvc784-2LV-c"
RTL_GLOBS = ["rtl/*.sv"]
SIM_SCRIPT_DIR = "scripts"
XDC_DIR = "constraints"
DEFAULT_XDC = "verify/ooc_default.xdc"

MODULES = {
    # ---- 연산 코어 ----
    "packed_pe":                    dict(sim=None,                            xdc="packed_pe.xdc",              impl=False),
    "sa_packed_4x8":                dict(sim=None,                            xdc="sa_packed_4x8.xdc",          impl=False),
    "sa_packed_dual_mode":          dict(sim=None,                            xdc=None,                         impl=False),
    "skew_buf":                     dict(sim=None,                            xdc="skew_buf.xdc",               impl=False),

    # ---- 윈도우/데이터 공급 ----
    "window_gen":                   dict(sim=None,                            xdc="window_gen.xdc",             impl=False),
    "window_gen_runtime":           dict(sim="run_window_runtime_dpic.tcl",   xdc=None,                         impl=False),
    "weight_loader":                dict(sim=None,                            xdc="weight_loader.xdc",          impl=False),
    "dual_mode_weight_buffer":      dict(sim="run_dual_mode_weight_dpic.tcl", xdc=None,                         impl=False),

    # ---- 후처리/풀링 ----
    "dual_lane_postprocess":        dict(sim="run_postprocess_dpic.tcl",      xdc=None,                         impl=False),
    "postprocess_array":            dict(sim=None,                            xdc=None,                         impl=False),
    "maxpool2x2_int8":              dict(sim="run_maxpool_dpic.tcl",          xdc=None,                         impl=False),
    "banked_maxpool2x2":            dict(sim="run_banked_maxpool_dpic.tcl",   xdc=None,                         impl=False),

    # ---- activation 서브시스템 ----
    "activation_pingpong_subsystem":dict(sim="run_activation_pingpong_dpic.tcl", xdc=None,                      impl=False),
    "activation_scalar_reader":     dict(sim="run_activation_scalar_reader.tcl", xdc=None,                      impl=False),
    "banked_activation_writer":     dict(sim="run_banked_writer.tcl",         xdc=None,                         impl=False),
    "activation_bank_set":          dict(sim=None,                            xdc=None,                         impl=False),

    # ---- 데이터패스 ----
    "conv_stream_datapath":         dict(sim="run_conv_stream_dpic.tcl",      xdc="conv_stream_datapath.xdc",   impl=True),
    "fc_stream_datapath":           dict(sim="run_fc_stream_dpic.tcl",        xdc=None,                         impl=False),
    "fc_activation_reader":         dict(sim="run_fc_activation_reader.tcl",  xdc=None,                         impl=False),
    "fc_vector_gen":                dict(sim=None,                            xdc=None,                         impl=False),
    "fc_group_skew":                dict(sim=None,                            xdc=None,                         impl=False),
    "fc_result_router":             dict(sim="run_output_router_fc.tcl",      xdc=None,                         impl=False),
    "column_result_router_runtime": dict(sim=None,                            xdc=None,                         impl=False),
    "column_result_router":         dict(sim=None,                            xdc=None,                         impl=False),
    "output_router":                dict(sim=None,                            xdc=None,                         impl=False),
    "conv_stream_writeback":        dict(sim=None,                            xdc=None,                         impl=False),

    # ---- 제어 ----
    "lenet_global_controller":      dict(sim="run_lenet_global_controller.tcl", xdc=None,                       impl=False),
    "lenet_param_loader":           dict(sim="run_lenet_param_loader.tcl",    xdc=None,                         impl=False),
    "lenet_compute_core":           dict(sim="run_lenet_compute_core_dpic.tcl", xdc=None,                       impl=False),
    "lenet_system_scheduler":       dict(sim=None,                            xdc=None,                         impl=False),

    # ---- 시스템 경계 ----
    "lenet_axi_lite_regs":          dict(sim="run_lenet_axi_lite_regs_dpic.tcl", xdc=None,                      impl=False),
    "lenet_dma_addr_gen":           dict(sim="run_lenet_dma_addr_gen_dpic.tcl", xdc="lenet_dma_addr_gen.xdc",   impl=False),
    "axi_dma_simple_master":        dict(sim=None,                            xdc=None,                         impl=False),
    "axis_lenet_ingress":           dict(sim="run_axis_lenet_ingress_dpic.tcl", xdc=None,                       impl=False),
    "axis_lenet_result":            dict(sim="run_axis_lenet_result_dpic.tcl", xdc=None,                        impl=False),

    # ---- 상위 ----
    "lenet5_accelerator_core":      dict(sim="run_lenet5_accelerator_core.tcl", xdc="lenet5_accelerator_core.xdc", impl=True),
    "lenet5_axis_wrapper":          dict(sim="run_lenet5_axis_wrapper_dpic.tcl", xdc="lenet5_axis_wrapper.xdc", impl=True),
}

# 게이트 순서 (fail-fast: 앞 게이트가 실패하면 뒤는 건너뜀)
GATES = ["g0_lint", "g1_elab", "g2_rtl", "g3_sim", "g4_synth", "g5_impl"]

# 기본 실행 게이트 (g5는 느려서 명시적으로 요청할 때만)
DEFAULT_GATES = ["g0_lint", "g1_elab", "g2_rtl", "g3_sim", "g4_synth"]

