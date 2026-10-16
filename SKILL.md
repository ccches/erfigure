---
name: erfigure
description: 「E-R 图（实体-联系图，陈氏记号法）」生成器——把实体/联系清单或一份 MySQL 建表脚本变成矢量 E-R 图（矩形=实体、菱形=联系、线上标基数 1/n/m）。同一份 schema 可出多种图：全局（总）图 0 属性、基本图只留主键、局部（分）图全属性（`--view`），可按实体切出局部子图并重新布局（`scope --focus`），也可**每张表单独出一张**（`entities`，图上只有一个框和它自己的字段；加 `--html` 还能把一张整体图 + 这套逐表图合成一份「左侧目录 / 右侧大图」的离线图册，整体图排在最前）；属性椭圆（主键带下划线、联系自身的属性）坐标可留空自动排位。内置四项几何自检（越界/框重叠/连线交叉/连线穿框）与「直排→求解器→拆图」分档路由器，排不动时会如实告知并给出最可能的原因。还可把规格变成一份单文件离线 HTML（`erfigure web`），在浏览器里拖动微调节点/属性、实时看四项自检，再导出 PNG（1×~4×，零依赖栅格化）/ SVG / 坐标回灌命令行。仅需 Python 标准库（PNG 需可选的 node + resvg）。触发词：E-R 图、ER图、实体联系图、实体关系图、数据库E-R图、画E-R图、从建表脚本画图、全局ER图、局部ER图、单体ER图、每张表一张图、E-R图册、单表ER图册、表结构图、论文里的数据库设计图。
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
│  ├─ erfigure.py              统一 CLI（gen / detail / views / scope / entities / from-ddl / route / check / web）
│  ├─ gen_er.py                总图生成器（含四项自检）
│  ├─ gen_er_detail.py         通用引擎（矩形 / 菱形 / 属性椭圆；--view 切 global/basic/full）
│  ├─ scope.py                 取局部：以某实体为中心切子图并重新布局
│  ├─ ddl_to_spec.py           建表脚本 → 规格（自动判实体 / 外键 / m:n；--detail 出局部图规格）
│  ├─ route_engine.py          分档路由器（确定性，LLM 须服从）
│  ├─ optimize_layout.py       布局求解器（两阶段贪心，代价与自检同口径）
│  ├─ draw.ps1 / draw.sh       一键包装（**ps1 必须 UTF-8 with BOM**）
│  ├─ render_svg2png.js        SVG → PNG（可选，需 Node）
│  └─ {stress_test,threshold_scan,topology_scan,boundary_scan,
│      optimize_bench,layout_hub,attr_layout_bench}.py   实测复现脚本
├─ webui/
│  ├─ erfigure-core.js         几何 + 四项自检的浏览器实现（浏览器 / Node 双用，纯函数、不碰 DOM）
│  ├─ editor.template.html     拖拽编辑器交互层（core 在构建时内联进来）
│  ├─ album.template.html      图册交互层（左侧「整体 / 实体表 / 联系」三组、右侧看大图；构建时注入内联 SVG）
│  ├─ shot-editor.png          编辑器截图（README 用）
│  └─ shot-album.png           图册截图（README 用）
├─ examples/
│  ├─ case1-from-ddl/          6 张表 → 5 实体 + 4 联系（含 m:n）→ 总图
│  ├─ case2-detail/            学生 ─选修─ 课程 的属性级局部图（坐标手写）
│  ├─ case3-auto-attrs/        同域 13 个属性，坐标全留空 → 自动排位
│  ├─ case4-global-pk/         全局结构 + 每实体 1 个主键属性（基本 E-R 图）
│  └─ case5-views/             同源四张图：全局 / 基本 / 全属性 / 局部（focus=student）
└─ tests/
   ├─ run_tests.py             134 项回归
   ├─ js-core-runner.js        把 core 跑到命令行（交叉验证用；需 Node，缺则 SKIP）
   ├─ golden.json              产物哈希基线
   └─ fixtures/                通用性夹具 + 枢纽拓扑规格
```

## 工作流（照做即可）

1. **拿到输入** —— 三种之一：
   - 用户给了建表脚本（`.sql`）→ 走 `from-ddl`（**首选**，结构信息最全）。
   - 用户口述表结构 / 有一份表清单 → 自己写成规格 JSON，再 `gen`。
   - 用户只要一张局部图（某两个实体的属性）→ 写局部图规格，走 `detail`；
     **属性坐标可以留空**，引擎自己排位（见「属性自动排位」）。
2. **补语义** —— 代码判不出、只有你看得出的东西：中文名、联系动词（「拥有 / 安置 / 触发」）、
   哪些 2 外键表是 m:n 联系、哪些外键是审计字段该排除。写进 `--config`。
3. **定范围与档位**（最容易被跳过的一步）—— 问清楚：要**整库总图**、**某个实体的局部图**，
   还是**每张表各一张**？总图要不要带属性？答案决定 `--view`（`global` / `basic` / `full`）、
   `scope --focus`，还是 `entities`（逐表一张，论文里讲表结构常用）。拿不准就用 `views`
   把三档各出一张给用户挑。
4. **跑生成** —— 上一节里的命令。
5. **读自检行** —— 四项必须全 0。非 0 就按它指的位置改坐标/改规格后再跑，**不要把坏图交出去**。
6. **读路由器结论** —— 如果 `from-ddl` 报了档 3（或你手动跑了 `route`），说明这张图**排不动**：
   不要硬交，按「排不动怎么办」一节处理。
7. **可选：拖拽微调** —— 自检已全 0、但你对位置不满意时（求解器把菱形推离连线中点、
   属性环朝向别扭），跑 `erfigure web spec.json -o editor.html`，在浏览器里拖到顺眼，
   导出坐标 JSON 回灌 `erfigure detail`。**布局取舍交给眼睛，正确性仍由命令行兜底。**
8. **可选 PNG** —— 用户要预览时才跑；主产物是 SVG。

## 命令

```bash
# 建表脚本 → 规格 → 图（一条链，最常用）
python scripts/erfigure.py from-ddl schema.sql -c config.json -o spec.json --svg fig.svg

# 建表脚本 → 局部图规格（列作属性椭圆）→ 一次出全三档视图
python scripts/erfigure.py from-ddl schema.sql -c config.json -o spec.json --detail
python scripts/erfigure.py views spec.json -d figs/

# 规格 → 总图 / 局部图；--view 换属性口径（global / basic / full）
python scripts/erfigure.py gen spec.json -o fig.svg
python scripts/erfigure.py detail detail-spec.json -o detail.svg --view basic

# 只画某个实体周围（局部图；--depth 按实体到实体算跳数）
python scripts/erfigure.py scope spec.json --focus course --depth 1 -o local.json --view full

# 一张表一张图（每张只有一个节点 + 它自己的属性；--png 顺带出位图）
# --html 再顺带一份图册页面：整体图 + 逐表图（单文件离线，给不装工具的人翻）
python scripts/erfigure.py entities spec.json -o singles/ [--kind all] [--name label] [--png] \
       [--html singles/图册.html] [--title "XX系统 · E-R 图册"] [--whole global|basic|full|off]

# 只问档位 / 只看自检（都不落盘，check 可直接进 CI）
python scripts/erfigure.py route spec.json
python scripts/erfigure.py check spec.json [--detail] [--view full]

# 拖拽微调：规格 → 单文件离线 HTML 编辑器（双击即用，不需要起服务）
python scripts/erfigure.py web spec.json -o editor.html [--view full] [--title "标题"] [--stem "导出文件名"]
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
- **坐标可以留空**：写成 `[所属节点, 属性名, 是否主键]`（三元素），或把 cx / cy 写 `null`，
  引擎会把属性等角铺在节点周围并自动避让（见下节）。顶层 `"auto_attrs": true` 或命令行
  `--auto-layout` 则连已给坐标也全部重排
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

## 先定档：属性画到多深（`--view`）

同一份规格可以出三种图，差别只在属性这一层 —— 范围由规格决定，档位只管深度：

| `--view` | 属性 | 教材叫法 | 用途 |
|---|---|---|---|
| `global` | 0 条 | 全局（总）E-R 图 | 讲系统有哪些事物、怎么关联 |
| `basic` | 只剩主键 | 基本 E-R 图 | 在一张图上同时看见实体、联系与主键 |
| `full`（默认） | 全部 | 局部（详）E-R 图 | 讲某个实体的字段构成 |

**出图前先问清楚要哪一种** —— 全局图按惯例不画属性，别默认就上 `full`。
一次出全三档（共用同一套骨架坐标，可叠着对照）：

```bash
python scripts/erfigure.py views spec.json -d figs/     # global / basic / full 各一张
```

## 取局部：图圈住多大（`--focus` / `--depth`）

`--view` 管深度，`scope` 管范围 —— 两轴正交。`--depth` 按**实体到实体**算跳数：

| `--depth` | 范围 |
|---|---|
| 0 | 只有该实体 |
| 1 | + 直接相连的实体与它们之间的联系（常用） |
| 2 | + 再往外一圈 |

```bash
python scripts/erfigure.py scope spec.json --focus course --depth 1 -o local.json --view full
```

菱形只在两端实体都留下时才保留（否则会剩一堆悬空菱形、坐标回落把画布撑虚）。
`scope` 会把子图规格落盘，想手工微调就改那份 JSON 再重跑。

## 一张表一张图（`erfigure entities`）

每张表单独一张，图上只有那张表的一个框和它的字段 —— 论文里逐表讲结构用的形态。
它**不落在「深度 × 范围」两轴里**，因为范围恒为「一个节点」。

```bash
python scripts/erfigure.py entities spec.json -o out/singles \
  [--kind rect|diamond|all] [--view basic|full] [--name id|label] \
  [--spec-out] [--png] [--html album.html] [--title "图册标题"] \
  [--whole auto|off|global|basic|full]
```

| 开关 | 作用 |
|---|---|
| `--kind` | `rect` 只出实体（默认）/ `diamond` 只出联系 / `all` 全部 |
| `--view` | `basic` 只画主键 / `full` 全部字段（默认） |
| `--name` | 文件名取节点 id（默认）或中文 label（重名自动加编号） |
| `--spec-out` | 同时写出每张图的规格 JSON |
| `--png` | 顺带栅格化到 `<outdir>/png/`（需 node + `@resvg/resvg-js`） |
| `--html` | 顺带出**图册页面**：整体图 + 全部逐表图（单文件离线 HTML） |
| `--whole` | 图册最前那张「整体图」的档位；默认 `auto` = 出图册时用 `global`（无属性总图） |

**没有属性的节点会跳过并如实报出来**（出出来是个白框，没有意义）—— 所以 `--kind all` 时，
被折成菱形且没有非外键列的中间表不会出图。

与 `scope --depth 0` 的区别：那条要求焦点是**实体**（沿实体图取子图，只是把邻居数收敛到 0），
且一次只出一张；`entities` 对矩形/菱形一视同仁，恒出「一个节点 + 它的属性」，能一次出全套。

`--spec-out` 是为**单张回炉**准备的：整套图里只有某一张不顺眼时，拿它那份 JSON 单独
`erfigure web` 拖，或改完坐标 `erfigure detail` 重出图 —— 实测与原图**逐字节一致**。

**图册（`--html`）** —— 把「整体 + 逐表」合成一份离线 HTML：左侧三组
（**整体 · 实体表 · 联系**，带字段数），点哪张换哪张；右侧大图可适应窗口 / 缩放，
标题栏带这张图的四项自检结论。可筛选（`/` 聚焦）、`↑↓` 翻页、`+` `−` `0` `1` 缩放、
单张另存 SVG。

**最前面那张是「整体图」**（全库一张）—— 于是「整库有哪些实体、怎么关联」与
「每张表有哪些字段」在一份页面里贯通，正好是论文图集的标准形态。它默认取 `global`
档（无属性总图），`--whole basic` 换带主键、`--whole full` 带全部属性、`--whole off`
不要；同时落盘为 `<outdir>/00-整体总图.svg`（`00-` 保证排在最前，也进 `--png`）。
**整体图不是另画的**：沿用规格已有坐标、只按档位裁属性，所以与
`erfigure detail spec.json --view V` 的输出**逐字节相同**（回归里逐档锁定）。

图册是**查看器**：SVG 字节直接复用已经写出的产物，不重算几何（回归锚死了「页里的 SVG
与磁盘文件逐字节一致」这条）。交给不装工具的人（老师、评审）自己翻正好；
要**改**图仍然走 `web` 编辑器改坐标、或改规格重跑。

## 属性自动排位（局部图）

属性坐标不必手写。引擎以宿主节点为中心，把它的属性**等角**铺在一圈上，相位扫描挑朝向；
一圈过不了就换更大的半径；仍不行退化为逐个贪心。

**关键：判据与四项自检同源**（同一套框多边形 + 同一套线段求交），所以「排位器认为可以」
就等于「自检会是 0」—— 不会出现「排完看着还行、一跑自检全红」。

避让对象：其它实体框、其它菱形、已放的属性椭圆、**联系主干线**、以及所有已放下的线段
（主干 + 属性挂线）。最后一项与「新线不穿旧框」必须成对 —— 只查一半的话，先放的线会穿过
后放的椭圆，**先后顺序直接决定自检结果**。

排完会**按实际内容整体居中并重定画布**，所以只要触发过自动布局，节点坐标会被平移
（这是该模式下唯一会动节点的地方）。

**规模边界**（`attr_layout_bench.py` 可复现，默认间距 480×380、3 列网格）：

| 实体数 | 每实体 2~10 属性 | 每实体 12 属性 |
|---|---|---|
| 1~12 | 四项自检全 0 | 需加大间距（`--gap 620` 即过） |

12 个 120×40 的椭圆绕一圈直径约 550px —— 间距不足时相邻实体的属性环必然重叠，那是
**空间不够**，不是排法有问题。同理，一个实体挂 12 个椭圆，图本身也不好看。

**什么时候别用它**：要精确复刻某张已定稿的图时，坐标手写更可控 —— 自动排位虽是确定性的
（同输入同输出），但未必是你想要的那个布局。

## 拖拽微调编辑器（`erfigure web`）

引擎算完坐标后，若要「再挪一下才顺眼」，把它变成一份**单文件、离线、零依赖**的 HTML：
双击用浏览器打开即可拖，不需要起服务、不联网。

```bash
python scripts/erfigure.py web spec.json -o editor.html --view full --title "选课 E-R 图"
```

| 操作 | 行为 |
|---|---|
| 拖矩形 / 菱形 | 移动节点；挂在它身上的属性椭圆按相同位移跟随 |
| 拖椭圆 | 单独移动某个属性（自动排位不理想时改落点） |
| 空白处拖 / 滚轮 | 平移画布 / 以光标为锚点缩放 |
| `Ctrl+Z` / `Ctrl+Y` | 撤销 / 重做（拖一次记一格） |
| 方向键（`Shift` 加速） | 选中节点 1px / 10px 微调 |
| 「重排属性」 | 对选中节点或整图重跑自动排位 |

拖动时**实时重算四项自检**并高亮违规：框重叠 / 连线穿框标红，连线交叉标橙。
`--view` 三档随时切换。三条出口：

- **PNG** —— 浏览器端栅格化（`SVG 字符串 → <img> → canvas → toBlob`），
  **零依赖、离线、不联网**（不需要 Node / resvg）；白底，倍率 **1×~4×**
  （论文插图建议 2× / 3×），顶到 canvas 面积上限会自动收敛并如实提示。
- **SVG** —— 矢量、直接插 Word；与命令行同坐标**逐字节一致**。
- **坐标 JSON** —— 回灌 `erfigure detail spec.json -o fig.svg` 重出图（正式交付走这条）。

**导出文件名主干**：`--stem` > `--title` > 规格文件名。什么都不给会得到 `spec.png`
这种交付时说不清是什么的名字，要正式出图就加 `--stem`。

**输入格式**：`web` 吃的是**局部图规格**（顶层有 `nodes` / `attrs`），即
`from-ddl --detail` / `scope` / `entities --spec-out` 的产物。总图规格（顶层 `entities` /
`relations`）不是它的输入 —— 总图没有属性层，也没有可微调的必要，直接用 `gen` 出。

**两条铁律**：

1. **正式交付走「导出坐标 → 命令行重跑」**。编辑器导出的 SVG 与 `erfigure detail`
   在同一坐标下**逐字节一致**（回归里逐案例锁定），来回切不会引入失真。
2. **几何有两份实现**（Python `gen_er_detail.py` + 浏览器 `webui/erfigure-core.js`），
   靠回归第 9 组（5 案例 × 3 档 = 15 组）保证**四项自检与 SVG 完全相同**。
   改任一边的几何常数 / 求交算法，**必须同时改另一边并跑回归**，否则会悄悄分叉。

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
2. 拆图 —— 这一步现在是**机械的**，别再手工挪坐标：
   - 整库出总图：`erfigure detail spec.json --view global -o total.svg`
   - 挑密度高的实体，各自出一张局部详图：
     `erfigure scope spec.json --focus <实体> --depth 1 -o local.json --view full`
   - 要「一表一图」就 `erfigure entities spec.json -o singles/`（一次出全套，
     不必逐个 `--focus`）；再挂 `--html singles/图册.html` 就得到一份「整体图在最前 +
     逐表图在后」的图册页面，适合把「整库结构 + 全部表结构」一次性交出去。
   - 合起来就是「总图 + 若干分图」。大 schema 论文图本来就是这么画的，不是退而求其次。
     （「挑哪几个实体」仍是语义判断、由你决定；「切出来画不画得下」由脚本保证。）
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
   同名坑在**属性自动排位**里又踩了一次 —— 只查「新线不穿旧框」、漏了「旧线不穿新框」，
   于是先放的属性挂线穿过后放的椭圆（实测 8 实体 × 6 属性稳定出 1 个 `line_thru`）。
   **教训：凡是「增量放置 + 增量检查」的地方，都要追问一句「反过来检查了吗」。**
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
12. **属性框的内部标识必须带宿主** —— 只按属性名当键会撞：不同实体下可以有同名属性
    （学生.姓名 / 教师.姓名），键写成 `attr:<属性名>` 会让两者的违规标记串到一起
    （表现为「一个姓名重叠，两个姓名一起变红」）。键用 `attr:<宿主>.<属性名>`。
    这条在 Python（`gen_er_detail.build()`）与浏览器（`erfigure-core.js` 的 `attrKey`）**两边都要一致**。
13. **几何常数 / 求交算法是「双份」的** —— `gen_er_detail.py` 与 `webui/erfigure-core.js`
    各有一份（`EW=150,EH=54,DW=140,DH=60,AW=120,AH=40`、12 边形逼近椭圆、线段求交等）。
    改一边不改另一边，编辑器里的自检与命令行就会分叉，而**只有回归第 9 组能发现**。
    改几何后先跑回归，别靠肉眼比对。

## 已知取舍

- **属性深度要先定档**：全局（总）图按惯例 0 属性（论文标准做法），基本图只留主键，
  详图才展开全部字段 —— 用 `--view` 切。局部图的属性也常是**节选**，属教科书式示意。
- 两个审计外键（`*.user_id` 这类）默认不进图 —— 它们是操作人记录，不是业务联系；要在 config 里排除。
- 宽度按「汉字约 0.53em」估算（宋体经验值）。换非等宽 CJK 字体可能估小导致横向溢出。
- **编辑器只做「试错」**：`erfigure web` 出的 HTML 不写回规格，导出的坐标 JSON 要回灌
  `erfigure detail` 才成为正式产物；几何因此有 Python / 浏览器两份，靠回归第 9 组锁死一致。
- **单体图的属性太多会密**：`entities` 是「一个节点 + 等角铺一圈」，一个表挂 12~13 个字段时
  椭圆会绕成一大圈、间距变紧（自检仍全 0，但观感一般）。字段特别多的表可以改用
  `--view basic` 只画主键，或手工在编辑器里重排。
- PNG 有两条路：编辑器里的「导出 PNG」是**浏览器端栅格化**，零依赖（顺手用这条）；
  `render_svg2png.js` 走 `@resvg/resvg-js`，适合批处理。后者依赖 resvg 版本、
  **不是确定性产物**，所以不纳入回归基线；前者依赖浏览器字体，同样不进纯 Python 回归
  （像素级验证在无头浏览器里单独做）。

## 回归测试

```bash
python tests/run_tests.py            # 134 项：确定性 / 产物一致 / 自检 / 导入器 / 路由 / 反向 / 属性自动排位 / 多档视图与取局部 / 单体图批量出口 / 图册页面（含整体图）/ 浏览器几何一致性 / CLI
python tests/run_tests.py --write    # 确认改动是有意的，重写 golden.json
```

改了生成器或示例输入后**一定跑一遍**：`--write` 之前先想清楚「这个字节变化是不是我要的」。
第 9 组（浏览器几何 ↔ Python 几何一致性）需要 `node`（`webui/erfigure-core.js` 走
`tests/js-core-runner.js` 直跑）；找不到 `node` 会**自动 SKIP**，不影响其余校验。

## 变更记录

- v0.8.0（2026-10-16）：图册**融合整体图** —— `entities --html` 出的页面里，
  最前面多一张「整体图」（全库一张，默认 `global` 无属性总图，`--whole` 可换
  `basic`/`full`/`off`），侧栏变成「整体 · 实体表 · 联系」三组。整体图沿用规格坐标、
  只按档位裁属性，因此与 `detail --view V` **逐字节一致**，并落盘为
  `<outdir>/00-整体总图.svg`（进 `--png`）。回归 124 → 134 项。
- v0.7.0（2026-10-16）：`entities --html` **单体图图册** —— 左侧列全部表（按实体 / 联系
  分组）、右侧看大图，可筛选 / 键盘翻页 / 缩放 / 单张另存 SVG；单文件离线，双击即用。
  图册只做**查看**（SVG 字节复用产物，不重算几何，回归锚死逐字节一致）；改图仍走 `web`。
  回归 113 → 124 项。
- v0.6.0（2026-10-16）：`erfigure entities` **一张表一张图** —— 每个节点单独出一张
  （只有一个框 + 它名下的属性）；`--kind` 选实体/联系/全部、`--name label` 用中文名、
  `--spec-out` 出规格 JSON（可单张回炉到 `web` / `detail`，实测逐字节一致）、
  `--png` 顺带栅格化；无属性节点跳过并报告。回归 101 → 113 项。
- v0.5.0（2026-10-16）：编辑器加**导出 PNG**（浏览器端 `SVG → canvas → toBlob`，零依赖离线，
  白底、1×~4×、超上限自动收敛）；`erfigure web --stem`（导出名主干，`--stem` > `--title` > 规格名）；
  回归 99 → 101 项（+2 条静态把关 PNG 出口）。
- v0.4.0（2026-10-15）：`erfigure web` 拖拽微调编辑器 —— 规格 → 单文件离线 HTML，
  浏览器里拖节点 / 属性、实时看四项自检、导出坐标回灌命令行；几何与自检的浏览器实现
  `webui/erfigure-core.js`（含截断/求交等，与 Python 同源）；修 `attr:` 键同名属性串号；
  回归 77 → 99 项（新增浏览器几何一致性组）。
- v0.3.1（2026-10-15）：修「同一对实体间 m:n 与 1:n 并存时，联系自身属性挂到错误菱形」的 bug
  （真实 12 表毕设 schema 触发）；配最小夹具。
- v0.3.0（2026-10-14）：`--view global|basic|full` 三档属性口径；`erfigure views` 一次出多档、
  `erfigure scope` 取局部子图（档 3 拆图的机械化）；`from-ddl --detail` 直接出局部图规格；
  示例 case5；回归 52 → 75 项。
- v0.2.0（2026-10-14）：局部图的**属性坐标可留空**，自动等角排位 + 避让（判据与四项自检同源）；
  示例 case3、属性自动排位规模基准 `attr_layout_bench.py`；回归 35 → 48 项。
- v0.1.0（2026-10-13）：总图 + 局部图 + 四项自检；DDL 导入器；分档路由器 + 求解器；
  统一 CLI 与包装层；两个示例 + 35 项回归测试；README / SKILL / LICENSE / CHANGELOG。

## 安全

只用 Python 标准库（`os` / `sys` / `re` / `json` / `math` / `argparse`），
**无网络请求、无子进程调用、无注册表写入**，仅读写命令行显式给出的路径。
可选 PNG 依赖 `@resvg/resvg-js` 缺失时会打印提示并以 code 0 退出，不污染构建流程。
