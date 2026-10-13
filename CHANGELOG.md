# Changelog

本项目的所有重要变更都记在这里。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.1.0] - 2026-10-13

首个版本。E-R 图（陈氏记号法）生成器 + DDL 导入器 + 分档路由 + 回归测试。

### Added

**生成**
- `scripts/gen_er.py`：总体 E-R 图（矩形 = 实体、菱形 = 联系、连线上标注基数），
  坐标由规格给出，输出矢量 SVG，无填充、无箭头。新增 `--spec` / `-o` / `--quiet`，
  旧的位置参数调用（`gen_er.py out.svg`）保持可用。
- `scripts/gen_er_detail.py`：局部 E-R 图 —— 属性椭圆（主键带下划线）与联系自身的属性。
  规格驱动（`--spec`），省略则用内置规格。
- 四项几何自检（纯函数，非零即失败）：`rect_out` 越界 / `box_overlap` 框重叠 /
  `line_cross` 连线交叉 / `line_thru` 连线穿框。

**从建表脚本生成**
- `scripts/ddl_to_spec.py`：解析 MySQL `CREATE TABLE`（列 / 主键 / 唯一键 / 索引 / 注释），
  按命名约定与显式外键约束推断联系，识别 m:n 中间表，分层 BFS 自动布局，
  再调路由器选档。语义部分（中文名、联系动词、哪些外键是审计字段）由 `--config` 提供。
- 实测：真实 12 张表的建表脚本 → 10 个实体 + 2 个 m:n 联系 + 9 条 1:n 联系，
  与手工精调的规格**集合完全一致**。

**布局求解器与路由**
- `scripts/optimize_layout.py`：两阶段贪心（菱形避让 + 可选实体微调），
  代价函数与自检**同口径**。
- `scripts/route_engine.py`：确定性路由器。档 0 直排 → 档 1 求解器 → 档 3 拆图；
  **判定依据是「跑一次生成器读自检」，不是表数**。
- `layout_policy.json`：四档策略与 LLM / 代码的职责切分。

**统一 CLI 与包装层**
- `scripts/erfigure.py`：`gen` / `detail` / `from-ddl` / `route` / `check` 五个子命令。
- `scripts/draw.ps1`（UTF-8 with BOM）、`scripts/draw.sh`、`scripts/render_svg2png.js`。

**实测复现脚本**（`scripts/`，可复跑出文档里的每一张表）
- `stress_test.py` 规模退化曲线；`optimize_bench.py` 求解器三档基准；
  `threshold_scan.py` 求解器能力边界；`boundary_scan.py` 边界 + 拓扑对比；
  `topology_scan.py` 拓扑决定难度；`layout_hub.py` 径向布局 spike。

**工程化**
- `tests/run_tests.py` + `tests/golden.json`：35 项回归（确定性、产物逐字节一致、
  自检、导入器通用性、路由分档、反向测试）。
- `examples/`：两个可复现示例（DDL 管道 / 属性级局部图）。
- README / SKILL.md / LICENSE / CHANGELOG / `.gitignore` / `.gitattributes`。

### Known limitations
- **档 2「整体布局引擎」未实现。** 实测枢纽型拓扑（一张表挂十几条线）失败的原因是
  几何过定：一个实体框周长 2×(150+54) = 408 px，挂不下 11 个 140 px 宽的菱形。
  这是「菱形贴连线中点」这个范式的天花板，调参解决不了 → 路由器会直接给档 3（拆图）。
- 求解器的可靠区间是**12~25 个实体**（随机分层拓扑 25 次全过）；30 以上显著衰减。
- 难度主因是**度的集中程度**，不是表数：n=25 / m=28 锁死时，边撒匀（最大度 4）
  求解器 3/3 通过，边向 3 个中心表集中（最大度 11）0/3。
- 表注释若是坏字节（被 `?` 替换过的）、无法还原的中文，工具只**检测并告警**，
  不做猜测式还原，中文名请在 `--config` 里补。

### Verified
- 两个示例的规格与 SVG：同一输入跑两次字节一致，且与已提交产物逐字节一致。
- 反向测试：把两个实体摆成重叠，`box_overlap` 被检出且 `erfigure check` 返回非 0。
- 导入器通用性夹具 `tests/fixtures/generality-test.sql` 守着三个曾真实发生过的解析缺陷
  （显式外键被误当索引丢掉、复合主键中间表漏判 m:n、注释转义单引号）。
