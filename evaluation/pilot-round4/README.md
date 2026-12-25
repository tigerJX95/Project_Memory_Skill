# 第四轮 / Round 4 — test queue checkpoint consistency

## Scope / 范围
Base: main commit `6e337cd2b4485db2d917edb9917cd5924318c027` (v0.6.0-test.3).
Candidate: v0.6.0-test.4. One functional hypothesis: inconsistent checkpoint summaries must not skip unexecuted work or report completion. Synthetic data only. Restore previously developed repository-side evaluator and both CI gates separately; no evaluator code/data enters the installation ZIP.

## Independent reproduction / 独立复现
Linux x86_64, Python 3.12.16; separate fictional two-check sources and database paths for each revision. Both plan without a DB, run with limit 1, return first done/complete=false, and resume only the second task to complete=true. Status leaves DB bytes unchanged. An independently altered copy of the interrupted DB lists both tasks in done while history and attempts contain only the first. Base status and resume return exit 0 and complete=true without running the second. Candidate status and resume return exit 2 and reject the inconsistent state; database bytes unchanged. Independent reviewer also observed unchanged status mtime. No test source or real archive modified, no network.

独立验证发现旧版可把缺少第二项实际历史的断点误判为完整通过；候选通过历史重放与验收结果校验拒绝此状态。正常中断、恢复与只读查询无回归。新代码使用 SQLite 只读连接执行 status；另增多行、重复任务/尝试、错项目、低于门槛、缺少历史的回归验证。该检查不是签名认证，不能辨别结构完全一致的伪造测试历史。变更技能脚本、源码、队列或依赖后须重新建立可信断点。

## Gates / 门禁
- 87 installer regression tests, including 8 new checkpoint tests: pass on Linux.
- 22 developer evaluator self-tests: pass on Linux.
- Independent comparison above supports keeping the functional fix. This is not a 100-point score, automatic skill activation measurement, native-client acceptance, or proof of execution for a coherent fabricated history.
- First hosted CI: Linux passed, Windows fixture cleanup reported six file-in-use errors because the new synthetic SQLite test connections used a transaction context but were not explicitly closed. Fixed test fixture cleanup with contextlib.closing; no runtime behavior or acceptance threshold changed. Re-run both hosted jobs before review. No actual held-out routing cases used this round.
