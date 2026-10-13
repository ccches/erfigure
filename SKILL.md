---
name: erfigure
description: 「E-R 图（实体-联系图，陈氏记号法）」生成器——把实体/联系清单或一份 MySQL 建表脚本变成矢量 E-R 图（矩形=实体、菱形=联系、线上标基数 1/n/m），另有属性级局部图（属性椭圆、主键带下划线、联系自身的属性）；内置四项几何自检（越界/框重叠/连线交叉/连线穿框）与「直排→求解器→拆图」分档路由器，排不动时会如实告知并给出最可能的原因。仅需 Python 标准库。触发词：E-R 图、ER图、实体联系图、实体关系图、数据库E-R图、画E-R图、从建表脚本画图、论文里的数据库设计图。
agent_created: true
---

# E-R 图生成器（erfigure）

把「实体 + 联系」的结构描述（或一份建表脚本）变成**矢量 E-R 图**：
矩形 = 实体（上中文名、下表名），菱形 = 联系，连线两端标基数；局部图另有属性椭圆（主键带下划线）。

核心思想：**不是手动画图，而是把图拆成可计算的数据交给脚本排布**。
改一个字重跑一次就行，永远不用手动摆位置 —— 但也因此必须让脚本告诉你「这次摆好了没有」。

```
erfigure/
├─ SKILL.md                    本文件（给 agent 的作战手册）
├─ README.md                   给人类用户的文档
├─ layout_policy.json          四档策略 + LLM / 代码职责切分
├─ scripts/
│  ├─ erfigure.py              统一 CLI（gen / detail / from-ddl / route / check）
│  ├─ gen_er.py                总图生成器（含四项自检）
│  ├─ gen_er_detail.py         局部图生成器（属性椭圆）
│  ├─ ddl_to_spec.py           建表脚本 → 规格（自动判实体 / 外键 / m:n 中间表）
│  ├─ route_engine.py          分档路由器（确定性，LLM 须服从）
│  ├─ optimize_layout.py       布局求解器（两阶段贪心，代价与自检同口径）
│  ├─ draw.ps1 / draw.sh       一键包装（**ps1 必须 UTF-8 with BOM**）
│  ├─ render_svg2png.js        SVG → PNG（可选，需 Node）
│  └─ {stress_test,threshold_scan,topology_scan,boundary_scan,
│      optimize_bench,layout_hub}.py   实测复现脚本
├─ examples/
│  ├─ case1-from-ddl/          6 张表 → 5 实体 + 4 联系（含 m:n）→ 总图
│  └─ case2-detail/            学生 ─选修─ 课程 的属性级局部图
└─ tests/
   ├─ run_tests.py             35 项回归
   ├─ golden.json              产物哈希基线
   └─ fixtures/                通用性夹具 + 枢纽拓扑规格
```

## 工作流（照做即可）

1. **拿到输入** —— 三种之一：
   - 用户给了建表脚本（`.sql`）→ 走 `from-ddl`（**首选**，结构信息最全）。
   - 用户口述表结构 / 有一份表清单 → 自己写成规格 JSON，再 `gen`。
   - 用户只要一张局部图（某两个实体的属性）→ 写局部图规格，走 `detail`。
2. **补语义** —— 代码判不出、只有你看得出的东西：中文名、联系动词（「拥有 / 安置 / 触发」）、
   哪些 2 外键表是 m:n 联系、哪些外键是审计字段该排除。写进 `--config`。
3. **跑生成** —— 一节里的命令。
4. **读自检行** —— 四项必须全 0。非 0 就按它指的位置改坐标/改规格后再跑，**不要把坏图交出去**。
5. **读路由器结论** —— 如果 `from-ddl` 报了档 3（或你手动跑了 `route`），说明这张图**排不动**：
   不要硬交，按「排不动怎么办」一节处理。
6. **可选 PNG** —— 用户要预览时才跑；主产物是 SVG。

## 命令

```bash
# 建表脚本 → 规格 → 图（一条链，最常用）
python scripts/erfigure.py from-ddl schema.sql -c config.json -o spec.json --svg fig.svg

# 规格 → 总图
python scripts/erfigure.py gen spec.json -o fig.svg

# 规格 → 局部图（属性椭圆 + 主键下划线）
python scripts/erfigure.py detail detail-spec.json -o detail.svg

# 只问档位 / 只看自检（都不落盘，check 可直接进 CI）
python scripts/erfigure.py route spec.json
python scripts/erfigure.py check spec.json [--detail]
```

Windows 包装层（自动找解释器 + 顺手渲染 PNG）：

```powershell
.\scripts\draw.ps1 from-ddl .\schema.sql -c .\config.json -o .\out\spec.json --svg .\out\fig.svg
```

包装层额外认两个开关（**不会**转发给 Python）：`-NoPng` 跳过 PNG、`-Python "<exe>"` 指定解释器。
也可以设 `$env:PYTHON`。

底层脚本也都能单独跑（`gen_er.py` / `gen_er_detail.py` / `ddl_to_spec.py` / `route_engine.py`
都有 `--help`）。注意**旧式位置参数的含义**：`gen_er.py <out.svg>` 里那个位置参数是**输出路径**
（为了兼容老命令）；而 `erfigure.py gen <spec.json>` 里第一个位置参数是**输入规格**。

## 规格格式

### 总图规格

```json
{
  "entities":  [["teacher", "教师", "teacher", 995, 390]],
  "relations": [["授课", "teacher", "course", 851, 154, "1", "n"]],
  "W": 1150, "H": 545
}
```

- `entities`：`[id, 中文名, 表名, 中心x, 中心y]`
- `relations`：`[联系名, 实体A, 实体B, 菱形中心x, 菱形中心y, A端基数, B端基数]`
  - 基数取 `1` / `n` / `m`；**m:n 必须画成菱形**（数据库里就是中间表）
  - 实体用 `id` 引用，不是中文名

### 局部图规格

```json
{
  "W": 1100, "H": 900,
  "nodes": {
    "student": {"kind": "rect", "label": "学生", "sub": "student", "cx": 550, "cy": 190},
    "enroll":  {"kind": "diamond", "label": "选修", "cx": 550, "cy": 505}
  },
  "attrs": [["student", "学号", 250, 75, true]],
  "relations": [["enroll", "student", "course", "m", "n"]]
}
```

- `nodes`：`kind` 为 `rect`（实体）或 `diamond`（联系）；`sub` 是表名小字
- `attrs`：`[所属节点, 属性名, 中心x, 中心y, 是否主键]` —— 主键为 `true` 时名字带下划线
- `relations`：`[联系节点, 实体A, 实体B, A端基数, B端基数]`（局部图里坐标由节点给，不重复）

### 语义配置文件（`--config`）

```json
{
  "entity_labels":   {"teacher": "授课教师"},
  "relation_labels": {"lesson.course_id": "包含", "enrollment": "选修"},
  "join_tables":     ["enrollment"],
  "exclude_fks":     ["borrow_record.operator_id"],
  "alias":           {"operator": "staff"}
}
```

键的写法：1:n 联系用 `"子表.外键列"`，m:n 联系用 `"中间表名"`。
`join_tables` 只在「结构上判不出来」时才需要（例如日志表也长着两个外键）。

## 自检项（全 0 才算通过）

| 字段 | 含义 | 性质 |
|---|---|---|
| `rect_out` | 图元越出画布 | **硬伤** |
| `box_overlap` | 实体框 / 菱形互相重叠 | **硬伤** |
| `line_thru` | 连线穿过非端点的框 | **硬伤** |
| `line_cross` | 两条连线真交叉（不含共享端点） | 规范不禁止，只伤可读性 |

**自检先写文件再校验**：不全 0 时 SVG 已经落盘（内容是最后一次布局的结果），只是退出码为 1。

**两个盲区**（自检看不见，但用户看得见）：
- 「自检全 0 ≠ 好看」—— 菱形被推离连线中点很远时自检照样通过（求解器的「靠近中点」惩罚很弱）。
- **基数数字粘连** —— 同一点周围多条线时数字可能挤在一起，自检不算它错。

## 分档路由：先问脚本，再决定交不交

`route` 的输出是确定性的，**你必须服从它，不得覆盖**：

| 档 | 含义 | 你该做什么 |
|---|---|---|
| 0 | 给定坐标直接过 | 直接出图 |
| 1 | 求解器只挪菱形后过 | 用 `from-ddl`（它会自动跑）或 `optimize_layout.py` 出图 |
| 2 | 整体布局引擎 | **未实现**；路由器不会返回 2，而是直接给 3 |
| 3 | 求解器也救不动 | **拆图**：按语义切成「总体图 + 若干局部图」，各自回到档 0/1 |

**不要用表数猜难度。** 实测锁死 n=25 / m=28：边撒匀（最大度 4）求解器 3/3 通过；
边向 3 个中心表集中（最大度 11）**0/3**。判据是「跑一次生成器读自检」+ 最大度数。

求解器可靠区间：**12~25 个实体**（随机分层拓扑 25 次全过）；30 以上衰减；49 以上失效。

## 排不动怎么办（档 3）

**不要硬交一张自检不通过的图，也不要谎称「大概没问题」。** 按下面来：

1. 先看路由器给的 `reason` —— 它会指名道姓：「中心表「设备」挂了 6 条联系，一个框周围摆不下这么多菱形」。
2. 拆图：把总体图收缩成「主干实体 + 主干联系」，把密集区域拆成 2~3 张局部图（局部图可以带属性）。
   大 schema 论文图本来就是这么画的，不是退而求其次。
3. 若用户坚持要一张全图：如实说明**几何过定**的原因（一个实体框周长 2×(150+54)=408 px，
   挂不下 11 个 140 px 宽的菱形），并说明这不是调参能解决的 —— 必须换范式（正交走线 /
   不把每条外键都画成菱形），而这超出了当前工具范围。

## 必踩的坑（都真实发生过）

### 使用侧

1. **基数标注不能用「线段固定比例」** —— `t=0.34` 时，长线上的数字跑到远离实体的地方，
   同一实体伸出的多条线把数字堆成一团（设备框周围 6 条线全挤在中段）。
   正解是「离本端固定 30 px」：`t = min(0.46, 30/L)`。
2. **椭圆不能用外接矩形做「线穿过」判定** —— 连线朝椭圆中心斜着走，必然擦过外接矩形的四个角，
   每条属性连线都被误报一次 `line_thru`。用 12 边形逼近椭圆才归零。
3. **求解器的代价函数必须与自检对称** —— 只算「我的线段 × 别人的框」、漏掉
   「我的框 × 别人的线段」时，贪心会把菱形挪到「自己很顺、横挡别人」的位置：
   自身代价不涨，真实自检却 `line_thru +1`（实测把 12 实体的 thru 从 1 抬到 5，越优化越差）。
   **教训：报「优化器改进了」之前，先验证优化器的内部代价与外部自检同口径。**
4. **建表脚本解析的四个坑**（`ddl_to_spec.py` 已内置防呆）：
   - 索引定义带 ` ASC` / ` USING BTREE` 修饰 → 必须只取每段**开头的标识符**，
     否则 `enrollment` 的复合唯一键整段识别不出来。
   - 判 m:n 中间表要**同时认复合主键与复合唯一键** —— 标准中间表常写
     `PRIMARY KEY (a, b)`，只查 UNIQUE INDEX 会漏判。
   - `CONSTRAINT \`fk_x\` FOREIGN KEY ...` 行首是 `CONSTRAINT` 不是 `FOREIGN`，
     按行首判断会被误当成 INDEX 而**把整条外键丢掉** → 要 `re.search(r'FOREIGN\s+KEY', ...)`。
   - `main()` 里若在 argparse 默认值中引用模块级变量，`global` 声明必须放函数**最前面**。
5. **乱码表注释救不回来** —— 若原字节已被 `?` 替换（例：`鑷?姩鍖栬?鍒欐棩蹇楄〃`），
   任何解码组合都补不回来。工具只**检测并告警**，不做猜测式还原 ——
   猜出来的中文比明说「不可读」更危险。中文名请在 `--config` 里补。
6. **`draw.ps1` 必须存成 UTF-8 with BOM** —— PowerShell 5.1 会把无 BOM 的 UTF-8 按 GBK 读。
   这条**同样适用于「调用方」的脚本**，而且极其隐蔽：你自己写一个无 BOM 的 `.ps1` 去调用本项目，
   脚本里的中文字面量（如 `--root "某某系统"`）会被读坏，于是生成出**内容乱码但自检照样通过**的图
   —— 因为期望值也是同一个乱码串，自洽得毫无破绽。排查时不要相信 stdout 的中文显示，
   直接比对 **Unicode 码点**。最干净的做法是把中文写进 JSON / SQL 注释，压根不走命令行。
7. **`param()` + `ValueFromRemainingArguments` 在 PowerShell 5.1 里不靠谱** ——
   想「把其余参数原样转发」时经常一个都绑不上，且**没有任何报错**。用自动变量 `$args` 自己遍历。
8. **`$ErrorActionPreference='Stop'` 会把 native 命令的 stderr 当成致命错误** ——
   被调起的程序只要往 stderr 写一个字，整个脚本当场终止。spawn 子进程前临时改成 `'Continue'`。

### 改这个仓库时（工程侧）

9. **不要并行编辑同一个文件** —— 同一轮里对同一个文件发多个编辑，**只有最后一个会落盘**，
   其余被静默回滚。实测踩过两次：① `gen_er.py` 的 `ENTITIES` 坐标与 `W` 常量被 `RELATIONS` 的写入盖掉；
   ② `route_engine.py` 补的 `import argparse` 被同轮的 `main()` 改写吞掉，直到运行时才报 `NameError`。
   **同一文件的多个修改必须串行发。**
10. **`.gitignore` 里的 `*.spec.json` 会误伤示例** —— 示例的规格就叫 `spec.json`/`*.spec.json`，
    一律忽略会让 `examples/` 空掉。要忽略就锚定到具体目录（`/output/`），不要用宽 glob。
11. **PowerShell 包装层的 `-o` 扫描要限定 `.svg`** —— 否则 `from-ddl -o spec.json` 会试图把
    JSON 渲染成 PNG。

## 已知取舍

- **总体图不含属性**是论文标准做法（属性见局部图）。局部图的属性也常是**节选**，属教科书式示意。
- 两个审计外键（`*.user_id` 这类）默认不进图 —— 它们是操作人记录，不是业务联系；要在 config 里排除。
- 宽度按「汉字约 0.53em」估算（宋体经验值）。换非等宽 CJK 字体可能估小导致横向溢出。
- PNG 渲染依赖 `@resvg/resvg-js` 的版本，**不是**确定性产物，所以不纳入回归基线。

## 回归测试

```bash
python tests/run_tests.py            # 35 项：确定性 / 产物一致 / 自检 / 导入器 / 路由 / 反向 / CLI
python tests/run_tests.py --write    # 确认改动是有意的，重写 golden.json
```

改了生成器或示例输入后**一定跑一遍**：`--write` 之前先想清楚「这个字节变化是不是我要的」。

## 变更记录

- v0.1.0（2026-10-13）：总图 + 局部图 + 四项自检；DDL 导入器；分档路由器 + 求解器；
  统一 CLI 与包装层；两个示例 + 35 项回归测试；README / SKILL / LICENSE / CHANGELOG。

## 安全

只用 Python 标准库（`os` / `sys` / `re` / `json` / `math` / `argparse`），
**无网络请求、无子进程调用、无注册表写入**，仅读写命令行显式给出的路径。
可选 PNG 依赖 `@resvg/resvg-js` 缺失时会打印提示并以 code 0 退出，不污染构建流程。
