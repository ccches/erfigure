# erfigure — 中文 E-R 图生成器（陈氏记号法）

[![tests](https://github.com/ccches/erfigure/actions/workflows/tests.yml/badge.svg)](https://github.com/ccches/erfigure/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

把「实体 + 联系」的清单，或一份 MySQL 建表脚本，一键生成**矢量 E-R 图**（SVG）：矩形 = 实体、菱形 = 联系、连线上标注基数（1 / n / m）。同一份 schema 可以出**多种图**——全局（总）E-R 图 / 基本 E-R 图 / 局部（分）E-R 图，属性深度与图的范围两个维度可自由组合。零强制依赖。

Turn a table list — or a raw `CREATE TABLE` script — into a clean SVG entity-relationship diagram (Chen notation), with a router that decides how hard the layout problem is and says so out loud.

**设计取向：语义交给 LLM，几何与判定交给脚本。** 大模型负责从建表脚本 / 需求文档里判断「哪些表是实体、哪些 m:n 中间表该折成菱形、哪些外键是审计字段不进图」；坐标、避让、布局、自检、选档全部由代码计算，结果可复现。**LLM 不得覆盖自检结论。**

<p>
  <img src="examples/case1-from-ddl/output/png/course-platform-er.png" alt="example: E-R diagram generated from a DDL script" width="78%">
</p>

*示例：一份 6 张表的建表脚本 → 5 个实体 + 4 条联系（1150×545）。`python scripts/erfigure.py from-ddl examples/case1-from-ddl/schema.sql -c examples/case1-from-ddl/config.json -o spec.json --svg fig.svg`*

---

## 快速开始

不需要 `pip install`，也没有强制依赖，Python 3.8+ 就能跑。

```bash
# ① 从建表脚本：SQL → 规格 → 图
python scripts/erfigure.py from-ddl examples/case1-from-ddl/schema.sql \
  -c examples/case1-from-ddl/config.json \
  -o out/spec.json --svg out/fig.svg

# ② 从规格 JSON 直接出图
python scripts/erfigure.py gen examples/case1-from-ddl/spec.json -o out/fig.svg

# ③ 属性级局部图（属性椭圆 + 主键下划线 + 联系自身的属性）
python scripts/erfigure.py detail examples/case2-detail/spec.json -o out/detail.svg

# ④ 属性坐标不用手写：只写 [实体, 属性名, 是否主键]，引擎自己铺环排位
python scripts/erfigure.py detail examples/case3-auto-attrs/spec.json -o out/detail.svg

# ⑤ 同一份规格换口径：全局不带属性 / 只带主键 / 全属性
python scripts/erfigure.py detail examples/case5-views/spec.json --view global -o out/global.svg
python scripts/erfigure.py detail examples/case5-views/spec.json --view basic  -o out/basic.svg

# ⑥ 一份规格一次出全三档，外加一个「只画 student 周围」的局部图
python scripts/erfigure.py views examples/case5-views/spec.json -d out/views
python scripts/erfigure.py views examples/case5-views/spec.json -d out/local --focus student --depth 1

# ⑦ 一张表一张图：每个实体（或联系）单独出一张 —— 只有一个节点 + 它名下的属性椭圆
#    加 --html 顺带出一份「图册页面」：整体图 + 逐表图都在里面（单文件离线，双击即用，
#    每一张都能拖着重排、并导出 SVG / PNG / 坐标）
python scripts/erfigure.py entities examples/case5-views/spec.json -o out/singles \
       --kind all --name label --html out/图册.html

# ⑧ 只问「这份规格该走哪一档引擎」，并只看自检，不落盘
python scripts/erfigure.py route examples/case1-from-ddl/spec.json
python scripts/erfigure.py check examples/case5-views/spec.json --detail --view full

# ⑨ 打开拖拽编辑器：引擎算完坐标后，在浏览器里拖着微调（单文件、离线、双击即用）
#    拖完可导出 PNG（1×~4×，白底）/ SVG / 坐标 JSON —— PNG 也是浏览器端栅格化，零依赖
python scripts/erfigure.py web examples/case5-views/spec.json -o out/editor.html --stem 选课平台-ER图
```

Windows 上有包装脚本，会自己找解释器，并顺手渲染 PNG：

```powershell
.\scripts\draw.ps1 gen .\examples\case1-from-ddl\spec.json -o .\out\fig.svg
```

跑完会打印两行，第二行是自检结果，**四项全 0 才算合格**，不合格以退出码 1 结束：

```
entities=5  relations=4
course-platform-er.svg             size=1150x545  rect_out=0  box_overlap=0  line_cross=0  line_thru=0
SVG -> .../course-platform-er.svg | self-check OK
```

注意：自检**先写文件再校验**。不全 0 时 SVG 已经落盘（内容是最后一次布局的结果），只是退出码为 1 —— 别把它当成品交付。输出目录不存在时会自动创建。

## 它产出的图长什么样

| 特性 | 说明 |
|---|---|
| 矢量 SVG | Word 2016+ / LibreOffice 可直接插入，缩放不模糊 |
| 陈氏记号法 | 矩形 = 实体（上中文名、下表名），菱形 = 联系，椭圆 = 属性（局部图） |
| 基数标注 | 连线两端标 `1` / `n` / `m`，贴着**本端**的框（不按线段固定比例，否则多个数字会在中段挤成一团） |
| 主键下划线 | 局部图里的主键属性名带下划线 |
| 无箭头、无填充色 | 图元一律 `fill="none"` + `stroke="black"`；另有一张白色底衬 `rect` 铺满画布 |
| 宋体优先 | 非 Windows 会回退到 Songti SC / Noto Serif CJK |
| 四项自检 | 越界、框重叠、连线交叉、连线穿框，任一不为 0 即本次生成不合格 |

## 为什么适合配合 Agent 使用

这个工具把「写什么」和「怎么画」彻底分开：

| 环节 | 谁来做 | 理由 |
|---|---|---|
| 读建表脚本 / 文档，判断实体与联系 | LLM | 本来就是模型擅长的：哪些表是主体、哪些是 m:n 中间表、哪些外键是审计字段 |
| 决定中文名与联系动词（「拥有 / 安置 / 触发」） | LLM 或人 | 语义判断，代码判不出来 |
| 坐标、避让、布局、基数落点 | 脚本 | 确定性计算，不靠模型猜像素 |
| 判断这张图对不对、该走哪一档 | 脚本自检 + 路由器 | 四项几何检查全 0 才产出；失败时打印具体是哪一项、哪个图元 |
| 排不动时决定拆图 | LLM 执行，但**档位由脚本给** | 拆图是语义活；「排不排得动」是几何事实，不能让模型自信地猜 |

对 agent 来说这是一份很干净的契约：**产出一份文本（规格或配置）→ 跑一条命令 → 读那一行自检输出**。

## 分档路由：多难算「难」

`route_engine.py` 是确定性纯函数，它先跑一遍生成器读自检，再决定档位：

| 档 | 引擎 | 触发条件 | 现状 |
|---|---|---|---|
| **0** | `gen_er` 直排 | 给定坐标已经过了全部硬性自检 | 可用 |
| **1** | `+ optimize_layout` 求解器 | 直排有硬伤，求解器只挪菱形后清零 | 可用 |
| **2** | 整体布局引擎（换范式） | 求解器救不动 | **未实现** —— 见下 |
| **3** | 拆图 | 求解器仍救不动 → 切成「总体图 + 局部图」 | 可用 —— **已机械化**：`--view global` 出总图、`scope --focus` 取局部（见上）|

**为什么不用表数选档**：实测锁死 n=25 / m=28，只变边怎么分布：

| 拓扑 | 最大度 | 直排通过 | 求解器通过 |
|---|---|---|---|
| 边撒匀（mesh） | 4 | 0/3 | **3/3** |
| 向 3 个中心表集中（hub） | 11 | 0/3 | **0/3** |
| 向 5 个中心表集中（hub） | 8 | 0/3 | **0/3** |

同样 25 张表、同样 28 条联系，**拓扑一集中就排不动**。所以决策输入是「自检 + 最大度数」，不是表数。

**求解器的可靠区间**（随机分层拓扑，联系数 = 1.1n，每档 5 个种子）：

| 实体数 | 12 | 14 | 16 | 18 | 20 | 22 | 25 | 30 | 36 | 49 | 64 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 合格率 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 | 1/3 | 2/3 | 0/3 | 0/3 |

⇒ **12~25 个实体**是求解器的可靠区间；30 以上衰减；49 以上基本失效。

**档 2 为什么没做**：枢纽型失败的原因是**几何过定** —— 一个实体框周长 2×(150+54) = 408 px，要挂 11 个 140 px 宽的菱形，怎么摆都重叠。径向布局（把卫星摊在中心表圆周上）能把交叉从 73 降到 27，但硬性自检仍是 0/3。这不是调参能解决的，必须换范式（正交走线 / 不把每条外键都画成菱形），所以路由器会**如实**给出档 3 并说明原因，而不是假装能排。

## 两种输入

### A. 规格 JSON（精确控制）

```json
{
  "entities": [["teacher", "教师", "teacher", 995, 390]],
  "relations": [["授课", "teacher", "course", 851, 154, "1", "n"]],
  "W": 1150, "H": 545
}
```

`entities` 每项是 `[id, 中文名, 表名, 中心x, 中心y]`；`relations` 每项是
`[联系名, 实体A, 实体B, 菱形中心x, 菱形中心y, A端基数, B端基数]`。

### 两种规格别混喂

| 种类 | 顶层键 | 吃它的命令 |
|---|---|---|
| **总图规格** | `entities` / `relations` / `W` / `H` | `gen` |
| **局部图规格** | `nodes` / `attrs` / `relations` / `W` / `H` | `detail` / `views` / `scope` / `entities` / `web` |

**看顶层键区分，不看文件名** —— 两者都常叫 `spec.json`。喂错不会抛裸 `KeyError`，
而是明确告诉你这是哪一类、该改用哪条命令：

```
规格种类不对：spec.json 是「局部图规格」（顶层 nodes / attrs / relations），本命令要的是「总图规格」（顶层 entities / relations）。
  → 改用：python scripts/erfigure.py detail spec.json -o out.svg
```

### B. MySQL 建表脚本（`from-ddl`）

自动做的事：

| 代码自动判 | 说明 |
|---|---|
| 实体 / 联系 | 表 → 实体；外键 → 联系 |
| 外键 | 优先读显式 `FOREIGN KEY ... REFERENCES`；没有就按命名约定（`*_id` → 词根表）推断 |
| m:n 中间表 | 判据 = 两外键 + 复合唯一键**或**复合主键 |
| 中文名 | 直接取表 `COMMENT`（自动去掉「表」后缀） |
| 布局 + 选档 | 分层 BFS 自动排坐标，再调路由器选档 |

留在 `--config` 里的语义（代码判不了的四类）：

```json
{
  "entity_labels":   {"teacher": "授课教师"},
  "relation_labels": {"lesson.course_id": "包含", "enrollment": "选修"},
  "join_tables":     ["enrollment"],
  "exclude_fks":     ["borrow_record.operator_id"],
  "alias":           {"operator": "staff"}
}
```

## 属性坐标可以留空（自动排位）

局部图的属性椭圆不必手写坐标。三种写法等价：

```json
"attrs": [
  ["student", "学号", true],               // ① 三元素：坐标留空
  ["student", "姓名", null, null, false],  // ② 五元素但 cx / cy 写 null
  ["student", "年级", 250, 75, false]      // ③ 坐标照写 —— 这一条就不动它
]
```

顶层加 `"auto_attrs": true`，或命令行加 `--auto-layout`，则连已给的坐标也一并忽略、重排一遍。

排位做法：以宿主节点为中心，把它的属性**等角**铺在一圈上，相位扫描挑朝向；一圈过不了就换更大的半径；仍不行退化为逐个贪心。

**判据与四项自检同源**（同一套框多边形 + 同一套线段求交），所以「排位器认为可以」就等于「自检会是 0」。避让的对象包括：其它实体框、其它菱形、已放的属性椭圆、**联系主干线**，以及所有已放下的线段（主干 + 属性挂线）。最后一项必须与「新线不穿旧框」成对，否则先后顺序会决定自检结果 —— 这是实测踩到过的坑。

排完会**按实际内容整体居中并重定画布**，所以只要触发过自动布局，节点坐标会被平移（这是该模式下唯一会动节点的地方）。

### 规模边界（`scripts/attr_layout_bench.py` 可复现）

默认实体间距 480×380、网格 3 列时：**1~12 个实体 × 每实体 2~10 个属性，四项自检全 0**，单次耗时从 <0.1s（小图）到约 3s（12 实体 × 10 属性）。

每实体属性数上到 12 个则需要同步加大实体间距 —— 12 个 120×40 的椭圆绕一圈直径约 550px，间距不足时相邻实体的属性环必然重叠。那是**空间不够，不是排法有问题**：

```bash
python scripts/attr_layout_bench.py --ents 8 --attrs 12 --gap 620   # 间距一加就过
```

顺带一句实话：一个实体挂 12 个椭圆，图本身已经不好看了 —— 教材到这一步也是改用「属性列表 + 数据字典」。

## 拖拽微调编辑器（`erfigure web`）

自动排位解决的是「大体放得下」，但总有几处想手动挪一挪 —— 某个菱形离得太远、两个属性挤在一起、
想把核心实体摆到中间。这条命令把引擎算好的图变成一份**可以在浏览器里拖着改**的单文件页面：

```bash
python scripts/erfigure.py web examples/case5-views/spec.json -o out/editor.html
# 双击 out/editor.html 即可 —— 单文件、离线、零依赖，不用起服务，不联网
```

<p>
  <img src="webui/shot-editor.png" alt="拖拽编辑器：拖矩形/菱形移动节点，属性跟随，违规实时标红" width="88%">
</p>

| 能做什么 | 怎么操作 |
|---|---|
| 移动节点 | 拖**矩形（实体）/ 菱形（联系）**，挂在它身上的属性椭圆按相同位移跟随 |
| 移动单个属性 | 拖**椭圆** —— 只动它自己，宿主框不动 |
| 平移 / 缩放画布 | 空白处拖动；滚轮以光标为锚点缩放；`0` 键适应窗口 |
| 换口径 | 顶部 `全局 / 基本 / 详图` 三档随时切，共用同一套骨架 |
| 实时自检 | 底部四项跟着拖动重算；框重叠 / 连线穿框标**红**，连线交叉标**橙** |
| 撤销 | `Ctrl+Z` / `Ctrl+Y`（拖一次记一格，单纯点选不占历史）；方向键微调 1px，`Shift` 10px |
| 重排属性 | 「重排属性」按钮：选中某节点就只重排它，未选中则整图重跑自动排位 |

**三条出口**

- **导出 PNG** —— 浏览器端把同一张图栅格化（`SVG 字符串 → <img> → canvas → toBlob`），
  **零依赖、离线、不联网**，不需要装 Node 或 resvg。白底（插 Word 不会有透明边），
  倍率可选 **1× / 2× / 3× / 4×**（论文插图建议 2× 或 3×），导出后状态栏回显实际像素与体积。
  倍率顶到浏览器 canvas 上限时会自动收敛并如实提示，而不是给你一张白图。
- **导出 SVG** —— 矢量、可无损缩放。渲染规则与命令行引擎一致（见下）。
- **导出坐标** —— 一份规格 JSON，回灌命令行重出图：

```bash
python scripts/erfigure.py detail spec.json -o fig.svg     # 与编辑器里看到的一致
```

正式交付建议走最后一条：**命令行才是唯一渲染源**，编辑器用于试错。

导出文件名的取值顺序是 `--stem` > `--title` > 规格文件名。都别给的话，`spec.json` 会导出成
`spec.png` 这种交付时说不清是什么的名字：

```bash
python scripts/erfigure.py web spec.json -o out/editor.html --stem 选课平台E-R图
```

**为什么判定要在浏览器里做**

拖拽是连续高频事件。如果每次移动都去问 Python，延迟会让拖动变成幻灯片。所以几何与四项自检
在浏览器里用**同一套判据**重新实现了一份（`webui/erfigure-core.js`，纯函数、可 Node 直跑）。

代价是几何有了两份实现，因此加了两道保险：

1. **交叉验证进回归**：`tests/js-core-runner.js` 把 core 跑到命令行上，同一份规格两边各跑一遍，
   要求四项自检与 SVG 输出**完全相同**（5 个案例 × 3 档，见回归第 9 组）。任何一边漂了测试就红。
2. **产物同一**：编辑器导出的 SVG 与 `erfigure detail` 在同一坐标下**逐字节一致**
   （实测 8292 字节全等）。所以「导出 SVG」可以直接用，不会出现「页面上看着对、命令行一跑不一样」。

**已知边界**

- 编辑器里的「越界」一项在勾选「画布跟随内容」时恒为 `—` —— 画布自动包住内容，这一项在编辑态
  没有意义；导出时会做一次归一化（把内容平移到留白内、按包围盒定画布），命令行那边恒为 0。
- 「自检全 0 ≠ 好看」这条仍然成立：菱形被拖离连线中点很远时自检照样通过，好看与否得自己看。

## 同一份 schema，多种图（深度 × 范围）

教材里的 E-R 图不止一种，差别不在「谁能画」，而在**属性画到多深、图圈住多大**。这两件事本工具都做成了开关，而且互相正交：

| 轴 | 开关 | 取值 |
|---|---|---|
| **深度**（属性画到多深） | `--view` | `global` 0 属性 / `basic` 只留主键 / `full` 全部属性 |
| **范围**（图圈住多大） | `--focus` + `--depth` | 整库，或某个实体往外 0 / 1 / 2 跳 |

于是常见的三种图就是同一套机制的两个取值：

| 教材叫法 | 怎么出 |
|---|---|
| 全局（总）E-R 图 | `--view global`（0 属性，只讲有哪些事物、怎么关联） |
| 基本 E-R 图 | `--view basic`（骨架 + 主键，主键带下划线） |
| 局部（分）E-R 图 | `--focus <实体> --view full`（某个实体周围的字段全展开） |

一条命令出全三档（同一套骨架坐标，出图后可以直接叠着对照）：

```bash
python scripts/erfigure.py views examples/case5-views/spec.json -d out/views
# out/views/course-platform-global.svg  ← 0 属性
# out/views/course-platform-basic.svg   ← 只剩主键
# out/views/course-platform-full.svg    ← 全部属性
```

要「局部」就加中心实体。`--depth` 按**实体到实体**算跳数（0 = 只有它自己，1 = 直接相连，2 = 再外一圈）：

```bash
python scripts/erfigure.py scope examples/case5-views/spec.json \
  --focus student --depth 1 -o out/local-student.json --view full
```

`scope` 不只是出图，还能把子图规格落盘 —— 想手工微调就改那份 JSON 再重跑。

**这是「大 schema 排不动」的出口。** 路由规则的档 3 是「拆图」，此前工具只能*建议*拆，现在 `scope` 把这一步机械化了：整库出总图（`global`），挑密度高的实体各自出一张局部详图（`focus` + `full`），合起来就是论文里那套「总图 + 若干分图」。

## 一张表一张图（`erfigure entities`）

还有一种常见交付形态：**每张表单独一张**，图上只有那张表的一个框和它的字段 ——
论文里逐表说明结构用的就是这种。它不落在上面那两轴里，因为范围恒为「一个节点」。

```bash
python scripts/erfigure.py entities examples/case5-views/spec.json -o out/singles
# out/singles/student.svg / course.svg / ...   每张里只有一个节点
```

| 开关 | 作用 |
|---|---|
| `--kind rect\|diamond\|all` | 出哪些节点：实体（默认）/ 联系 / 全部 |
| `--view basic\|full` | 只画主键，还是画全部字段（默认 `full`） |
| `--name id\|label` | 文件名取节点 id（默认）还是中文名（重名自动加编号） |
| `--spec-out` | 同时写出每张图的规格 JSON |
| `--png` | 顺带栅格化到 `<outdir>/png/`（需 node + `@resvg/resvg-js`） |
| `--html FILE` | 顺带出一份**图册页面**：整体图 + 全部逐表图（单文件离线 HTML，每张可拖可导出） |
| `--whole auto\|off\|global\|basic\|full` | 图册最前那张「整体图」的档位；默认 `auto` = 出图册时用 `global`（无属性总图） |

**没有属性的节点会被跳过并如实报出来** —— 出出来是个白框，没有意义。

`--spec-out` 的价值在**单张回炉**：整套图里只有某一张排得不顺眼时，拿它那份 JSON
单独开编辑器拖，或改完坐标重出图。这条闭环实测是逐字节一致的：

```bash
python scripts/erfigure.py entities spec.json -o out/singles --spec-out
python scripts/erfigure.py web    out/singles/student.spec.json -o out/singles/student-editor.html
python scripts/erfigure.py detail out/singles/student.spec.json -o out/singles/re.svg   # 与 student.svg 全等
```

### 图册页面（`--html`）：整体 + 逐表，一本能翻也能改的册子

```bash
python scripts/erfigure.py entities spec.json -o out/singles --kind all --name label \
       --html out/图册.html --title "选课平台 · E-R 图册"
```

一份离线 HTML，双击就开：**左侧三组 —— 整体 · 实体表 · 联系**，点哪张换哪张；
右侧大图可适应窗口 / 原始大小 / 缩放，标题栏还带这张图的四项自检结论。

**最前面那张是「整体图」**（全库一张），于是「整体 → 逐表」在一份页面里贯通：
先看全库有哪些实体、怎么关联，再点进每张表看它的字段。整体图默认取 `global` 档
（无属性总图），`--whole basic` 换成带主键、`--whole full` 带全部属性，
`--whole off` 不要它。它同时落盘为 `<outdir>/00-整体总图.svg`（排在最前，也进 `--png`）。

<img src="webui/shot-album.png" alt="E-R 图册：左侧三组（整体 / 实体表 / 联系），右侧看大图，可拖动微调、可缩放、可导出 SVG / PNG" width="88%">

**图册里的每一张都能拖** —— 整体图和逐表单体图都是一个小编辑器，与 `erfigure web`
那套同源（页面里内联的是同一份浏览器端几何实现）：

| 操作 | |
|---|---|
| 点侧栏 / `↑` `↓`（或 `j` `k`） | 换图 |
| 筛选框（`/` 聚焦） | 中文名与表名都能匹配，空分组自动收起 |
| 拖 **矩形 / 菱形 / 椭圆** | 微调位置（拖节点时它名下的属性跟着走） |
| 空白处拖动、滚轮 / `+` `−` / `Ctrl+滚轮` | 平移 / 缩放；`0` 适应窗口，`1` 原始大小 |
| `Shift`+方向键 | 微移选中元素（1px） |
| `Ctrl+Z` / `Ctrl+Y` | 撤销 / 重做（每张图各 120 步） |
| 重排属性 / 重置 | 重排选中节点的属性半径 / 回到自动生成的坐标 |
| 跟随内容 | 画布随内容自动扩展（默认关 —— 保持与引擎给出的画布一致） |
| 导出 SVG / PNG / 坐标 | 存成文件；PNG 在浏览器端栅格化（1×~4×），坐标可回灌命令行重出图 |

底栏实时给四项自检（与 `erfigure check` 同源），顶栏在改动后显示「已修改」。
**每张图的改动各自独立**，切走再切回来还在；`?` 里有完整说明。

**图册与命令行的一致性没有丢。** 页面内联的是 `webui/erfigure-core.js`（与
`scripts/gen_er_detail.py` 逐行对照的那份实现），每一项带着自己的几何数据
（`spec` + `view`）。回归里锚死了「用 spec 重画的 SVG 必须与磁盘上的 `.svg` 逐字节一致」，
所以页里的初始画面、导出产物与命令行三者对齐；没动过的那一张，「导出 SVG」直接给原文件。
正式交付仍建议走「导出坐标 → `erfigure detail` 重跑」：命令行是唯一渲染源，页面用于试错。

## 五个参考案例（可直接复现）

| | 案例一 | 案例二 | 案例三 | 案例四 | 案例五 |
|---|---|---|---|---|---|
| 输入 | `examples/case1-from-ddl/schema.sql` + `config.json` | `examples/case2-detail/spec.json` | `examples/case3-auto-attrs/spec.json` | `examples/case4-global-pk/spec.json` | `examples/case5-views/spec.json` |
| 内容 | 在线课程平台：6 张表 → 5 实体 + 4 联系（含 1 个 m:n） | 学生 ─选修─ 课程 的属性级局部图，坐标手写 | 同域 3 实体 + 2 联系 + 13 属性，**属性坐标全部留空** | 全局结构（5 实体 + 4 联系）上只挂**主键**属性，坐标留空 | 同源四张图：全局 / 基本 / 全属性 / 局部（focus=student depth=1） |
| 产出尺寸 | 1150×545 | 1100×900 | 1057×758 | 1178×412 | 1150×545 · 1178×412 · 1294×478 · 478×337 |
| 自检 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |

案例四对应教材里的**基本 E-R 图**：全局图按惯例不画属性（属性下沉到分 E-R 图和数据字典），若要在一张图上同时保留实体、联系与属性，通行折中是**只保留主键**。

案例五则把「同一份 schema → 多张图」整条链跑通：`spec.json` 由 case1 的建表脚本 `--detail` 派生（列 → 属性椭圆，主键带下划线、外键不画、m:n 中间表的其余列挂到菱形上），再按不同 `--view` / `--focus` 出四张图。想核对那张局部图的来路：`spec.json` 是源（5 实体 / 4 联系 / 11 属性），`local-student.json` 是从它切出的子图（2 实体 / 1 联系 / 5 属性）。

五个案例的 `output/` 都存了**预期产出的 SVG + PNG**，可以直接打开对标。复现校验：跑 `python tests/run_tests.py`，它会重新生成并逐字节比对。

## 四项自检

| 字段 | 含义 | 合格值 |
|---|---|---|
| `rect_out` | 图元越出画布 | 0 |
| `box_overlap` | 实体框 / 菱形互相重叠 | 0 |
| `line_cross` | 两条连线真交叉（不含共享端点） | 0 |
| `line_thru` | 连线穿过非端点的框 | 0 |

前 4 项在 `route_engine` 里还分硬 / 软：`rect_out` / `box_overlap` / `line_thru` 是**任何情况都不该有的硬伤**；`line_cross` 规范不禁止、只伤可读性，所以求解器的交叉权重刻意压得很低（先把硬伤清掉更重要）。

**自检管不了的事**（已知盲区）：①「自检全 0 ≠ 好看」—— 菱形被推离连线中点很远时自检照样通过；② 基数数字**粘连**（两个数字挤在一起）自检查不出来。

## 参数

`erfigure` 子命令：

| 子命令 | 作用 |
|---|---|
| `gen <spec.json> [-o out.svg] [--quiet]` | 规格 → 总图（`entities` / `relations` 格式） |
| `detail <spec.json> [-o out.svg] [--quiet] [--view global\|basic\|full] [--auto-layout]` | 规格 → 局部图 / 基本图 / 总图（`nodes` / `attrs` 格式） |
| `views <spec.json> -d DIR [--views global,basic,full] [--stem S] [--focus F] [--depth N]` | 一份规格 → 多档视图各出一张（可先取局部） |
| `scope <spec.json> --focus F [-o local.json] [--depth N] [--view V] [--svg out.svg]` | 以某实体为中心切出局部子图并重新布局 |
| `entities <spec.json> -o DIR [--kind rect\|diamond\|all] [--name id\|label] [--spec-out] [--png] [--html FILE] [--whole V]` | 一张表一张图：每个节点一张单体属性图；`--html` 顺带出**图册页面**（整体图 + 逐表图，每张可拖可导出 SVG / PNG / 坐标） |
| `web <spec.json> -o editor.html [--view V] [--title T] [--stem S]` | 规格 → 单文件拖拽微调编辑器（离线 HTML；拖完可导出 PNG / SVG / 坐标） |
| `from-ddl <schema.sql> -o spec.json [-c cfg.json] [--detail] [--views DIR] [--svg fig.svg] [--gap 280,235] [--margin 155] [--no-route]` | 建表脚本 → 规格（`--detail` 直接出局部图规格；+ 可选出图 / 多档视图） |
| `route <spec.json>` | 打印档位结论、证据、最可能的原因 |
| `check <spec.json> [--detail] [--view V]` | 只跑四项自检，不落盘（适合 CI） |

底层脚本也都能单独跑（`--help` 查看）。

## PNG：两条路

**主产物是 SVG。** 想要位图有两条路，按「要不要装东西」选：

| 路线 | 依赖 | 适用 |
|---|---|---|
| 编辑器里的「导出 PNG」 | **无** —— 浏览器端栅格化 | 拖完顺手出图，1×~4× 可选、白底 |
| `node scripts/render_svg2png.js` | `@resvg/resvg-js` | 批处理 / CI 里对一批 SVG 量产 PNG |

命令行这条路：

```bash
npm install                                   # 只装一个可选依赖 @resvg/resvg-js
node scripts/render_svg2png.js out/fig.svg     # 输出到 out/png/
```

`package.json` 里 `@resvg/resvg-js` 写在 `optionalDependencies` —— 装不上也不影响主流程。

没有 Node 也能用：`render_svg2png.js` 会打印一句提示并**正常退出（code 0）**，不污染构建流程。

## 回归测试

```bash
python tests/run_tests.py            # 149 项校验
python tests/run_tests.py --write    # 确认改动是有意的，重写 golden.json
```

覆盖：确定性（同输入两次字节一致）、产物与已提交版本逐字节一致、四项自检全 0、
导入器通用性夹具（显式外键 / 复合主键中间表 / 注释转义单引号）、路由分档、
反向测试（故意重叠必须被检出并非 0 退出）、自动属性布局（确实重排了坐标、可复现、
6×6 规模不退化）、多档视图与局部取图（三档各自的属性数 / 尺寸 / 自检、局部深度单调、
两轴叠加、**`gen` 与 `detail --view global` 在同一坐标下 SVG 逐字节一致且四项自检结论相同**）、
单体图批量出口（每实体一张、每张只含一个节点且无联系、属性数对得上、
规格回灌后逐字节一致、无属性节点跳过并报告）、**图册页面**（张数对得上、条目带元数据、
页里的 SVG 与磁盘产物逐字节一致、**每项都带几何数据且「用 spec 重画 == 磁盘 SVG」**、
自包含无外链、含几何实现 / 节点命中层 / 撤销 / 导出 PNG / 导出坐标 / 画布跟随、
整体图在条目最前且与 `detail --view V` 逐字节一致、`--whole off/basic/full` 三条分支各自成立）、
**浏览器几何 ↔ Python 几何一致性**（见下）、CLI 可用性。

最后一组需要 `node`（找不到会自动 SKIP，不影响其余校验）：它把编辑器的几何实现
`webui/erfigure-core.js` 跑到命令行上，对 5 个案例 × 3 档逐一比对四项自检与 SVG 输出，
另加一条「故意重叠必须报错」的反向断言 —— 这是「编辑器里的判定与命令行同源」这件事的凭据；
编辑器的**单文件自包含**与 **PNG 出口**（canvas 栅格化路径、倍率选择）也在此组静态把关。
PNG 的像素级验证在无头浏览器里做，不进这套纯 Python 回归。

## 复现实测数据

README 里的每张表都能用 `scripts/` 下的脚本重跑出来（都是确定性纯计算，不联网）：

| 脚本 | 复现什么 |
|---|---|
| `stress_test.py` | 规模退化曲线（平铺 vs 分层） |
| `threshold_scan.py` | 求解器可靠区间 12~25 |
| `topology_scan.py` | 锁死 n / m，证明难度由度分布决定 |
| `boundary_scan.py` | 边界扫描 + 枢纽/网格对比 |
| `optimize_bench.py` | 求解器三档策略基准 |
| `layout_hub.py` | 径向布局 spike（为什么档 2 不是调参问题） |
| `attr_layout_bench.py` | 属性自动布局的规模边界（多少实体 × 多少属性还排得齐） |

## 已知限制

1. **档 2 未实现**（见上）。大 schema 请用档 3 拆图。
2. **属性深度要先定档**：全局（总）E-R 图按惯例不画属性（论文的标准做法），基本 E-R 图只留主键，详图才展开全部字段 —— 用 `--view` 切，别在一张图上既要「全局」又要「全属性」。详图的属性坐标可以留空、交给自动排位（见上）。
3. **`gen` 与 `detail --view global` 的产物可能差 0.1px —— 这是规格精度差异，不是渲染分叉。**
   `from-ddl --detail` 产出的局部图规格把节点坐标 `round(x, 1)` 截到一位小数，
   而不带 `--detail` 的总图规格保留全精度。于是同一份 schema 走两条路，
   尺寸与四项自检完全相同，但个别数字会差 0.1px（例：`y="144.6"` vs `y="144.5"`）。
   两套渲染器在**同一套坐标下逐字节一致**，回归里有断言锁着。
   要完全对齐就别混用：`--detail` 出的规格一路走 `detail` / `views` / `entities`，不带 `--detail` 的走 `gen`。
4. **字宽是估算的。** 实体框按「汉字约 0.53em」定宽，换非等宽 CJK 字体时估宽可能偏小。
5. **表注释若是坏字节无法还原。** 判据：含 `?` 且含非 ASCII。工具只检测并告警，
   不做猜测式还原 —— 猜出来的中文比明说「不可读」更危险。中文名请在 config 里补。
6. **尽量别用命令行传中文。** 若把调用语句写进 `.ps1` 脚本，该脚本必须存成
   UTF-8 **with BOM**，否则中文字面量会被 PowerShell 5.1 按 GBK 读坏，
   生成「内容乱码但自检依然全 0」的图。最稳的做法是把中文写进规格 JSON 或建表脚本的注释。

## 作为 Agent Skill 使用

整目录放进你的 skills 目录即可当成 Agent Skill 用（Claude Code / WorkBuddy / Cursor 等）。
`SKILL.md` 是给 agent 看的调用手册：先问清什么 → 写成什么格式 → 跑哪条命令 → 看哪行输出判断成败。

## 变更记录

见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

MIT License — 详见 [LICENSE](LICENSE)。
