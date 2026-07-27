# harness.tcl -- Vivado 측 게이트 실행기 (G2/G4/G5).
#
#   vivado -mode batch -source verify/harness.tcl \
#          -tclargs <module> <gate> <art_dir> <part> <rtl_globs_csv> [xdc]
#
# 설계 원칙: 여기서는 판정하지 않는다. 로그와 리포트만 만들고
# verify/audit.py 가 정책에 따라 PASS/FAIL 을 결정한다.
# 그래야 규칙을 바꿔도 툴을 다시 돌릴 필요가 없다.
#
# 프로젝트 비종속 — 설정은 전부 verify/registry.py 에서 인자로 넘어온다.

set module    [lindex $argv 0]
set gate      [lindex $argv 1]
set art_dir   [lindex $argv 2]
set part      [lindex $argv 3]
set rtl_globs [split [lindex $argv 4] ","]
set xdc       [expr {[llength $argv] > 5 ? [lindex $argv 5] : ""}]

# 스레드는 항상 머신 최대로.
set nthreads 8
catch { set nthreads [string trim [exec nproc]] }
set_param general.maxThreads $nthreads
puts "HARNESS: maxThreads=$nthreads part=$part module=$module gate=$gate"

file mkdir $art_dir

# 소스를 전부 읽고 -top 으로 고른다. 의존성 목록을 관리하지 않아도 되고,
# 덤으로 모든 파일이 매번 문법 검사를 받는다.
set nsrc 0
foreach g $rtl_globs {
    foreach f [lsort [glob -nocomplain $g]] {
        read_verilog -sv $f
        incr nsrc
    }
}
puts "HARNESS: read $nsrc source file(s)"
if {$nsrc == 0} {
    puts "ERROR: RTL_GLOBS 에 해당하는 소스가 없습니다: $rtl_globs"
    exit 1
}

if {$xdc ne "" && [file exists $xdc]} {
    read_xdc $xdc
    puts "HARNESS: xdc=$xdc"
} else {
    puts "HARNESS: xdc 없음 (제약 없이 진행)"
}

proc dump_reports {art_dir prefix} {
    # AMD 공식 진단 명령. 버전에 따라 없을 수 있으므로 전부 catch.
    catch { report_utilization      -file $art_dir/${prefix}_util.rpt }
    catch { report_timing_summary   -file $art_dir/${prefix}_timing.rpt }
    catch { report_methodology      -file $art_dir/${prefix}_methodology.rpt }
    catch { report_drc              -file $art_dir/${prefix}_drc.rpt }
    catch { report_cdc -details     -file $art_dir/${prefix}_cdc.rpt }
    catch { report_qor_assessment   -file $art_dir/${prefix}_qor_assessment.rpt }
    catch { report_high_fanout_nets -file $art_dir/${prefix}_fanout.rpt }
}

switch -- $gate {
    g2_rtl {
        # RTL elaboration 만 — 매핑 없이 latch/multi-driver 를 몇 초 만에 잡는다.
        synth_design -rtl -top $module -part $part -mode out_of_context
        catch { write_checkpoint -force $art_dir/${module}_rtl.dcp }
    }

    g4_synth {
        synth_design -top $module -part $part -mode out_of_context
        catch { write_checkpoint -force $art_dir/${module}_synth.dcp }
        dump_reports $art_dir synth
        catch { report_qor_suggestions -file $art_dir/synth_qor_suggestions.rpt }
    }

    g5_impl {
        synth_design -top $module -part $part -mode out_of_context
        opt_design
        place_design
        route_design
        catch { write_checkpoint -force $art_dir/${module}_route.dcp }
        dump_reports $art_dir impl
        catch { report_route_status -file $art_dir/impl_route_status.rpt }
        catch { report_power        -file $art_dir/impl_power.rpt }
        catch { report_timing -delay_type min_max -max_paths 10 \
                    -file $art_dir/impl_timing_paths.rpt }
    }

    default {
        puts "ERROR: unknown gate $gate"
        exit 1
    }
}

puts "HARNESS_GATE_DONE $module $gate"
