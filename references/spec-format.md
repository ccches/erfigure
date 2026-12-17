# 规格格式（完整版）

SKILL.md 只留最小可用片段。需要写规格、改规格、或排查「规格喂错」时看这里。

## 两种规格，别混喂

| 种类 | 顶层键 | 吃它的命令 | 产出 |
|---|---|---|---|
| **总图规格** | `entities` / `relations` / `W` / `H` | `erfigure gen` | 无属性的全局总图 |
| **局部图规格** | `nodes` / `attrs` / `relations` / `W` / `H` | `erfigure detail` / `views` / `scope` / `entities` / `web` | 可带属性的图（按 `--view` 裁属性） |

两者都叫 `spec.json`，**看顶层键区分，不看文件名**。喂错会得到明确提示（不是裸 KeyError），
提示里直接给出该改用哪条命令。

## 总图规格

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

## 局部图规格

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
  引擎会把属性等角铺在节点周围并自动避让。顶层 `"auto_attrs": true` 或命令行
  `--auto-layout` 则连已给坐标也全部重排
- `relations`：`[联系节点, 实体A, 实体B, A端基数, B端基数]`（局部图里坐标由节点给，不重复）

## 语义配置文件（`from-ddl --config`）

```json
{
  "entity_labels":   {"teacher": "授课教师"},
  "relation_labels": {"lesson.course_id": "包含", "enrollment": "选修"},
  "attr_labels":     {"teacher.name": "姓名", "week_structure": "周结构"},
  "join_tables":     ["enrollment"],
  "exclude_fks":     ["borrow_record.operator_id"],
  "alias":           {"operator": "staff"}
}
```

键的写法：1:n 联系用 `"子表.外键列"`，m:n 联系用 `"中间表名"`。
`join_tables` 只在「结构上判不出来」时才需要（例如日志表也长着两个外键）。

### `attr_labels`：属性显示名覆盖（优先级最高）

属性名默认取**列注释**（`_col_label`：attr_labels > 列注释 > 列名）。但列注释常常是
给开发看的说明句 —— 枚举取值、JSON 结构、注意事项，直接上图会溢出椭圆：

| 列 | 列注释（默认会当属性名） | 估算宽 |
|---|---|---|
| `week_structure` | `周结构：[{day_of_week,type,focus,actions:[{name,sets,reps,rest,note}]},...]` | 613px |
| `type` | `EXPIRE到期预警/NO_SHOW爽约/BAN禁约/NOTICE公告/REPAIR报修/SYSTEM` | 502px |

椭圆在文字半高处可用的水平宽度约 **111px**（rx=60、字号 15px），所以超过就穿出去。
`attr_labels` 用 `表名.列名` 定位（也可只写列名，全局生效），把它改成论文口径的短名：

```json
{"fitness_profile.period_cycle_days": "周期天数",
 "static_training_plan.days_json": "周结构",
 "message.type": "消息类型"}
```

写完用 `_audit` 式核查：逐条算 `text_w(name) <= 椭圆可用宽`，应为 0 条溢出。
中文短名控制在 6 个汉字内（90px）最稳妥。

### 属性椭圆宽度自适应

椭圆宽度**按文字自适应**：`attr_w(name) = max(120, ceil(text_w(name) + 24))`，
`text_w` 按 CJK/全角 1.0em、其余 0.55em 估算（`unicodedata.east_asian_width`）。

- 短名仍返回 120 —— 对既有示例是 **no-op**，回归基线不变
- 两份几何实现必须同步改：`scripts/gen_er_detail.py` 与 `webui/erfigure-core.js`
  （回归第 9 组「浏览器几何 ↔ Python 几何一致性」会抓出不一致）
- 排位时每个属性各用各的宽（`ws[m]`），不是单一 `AW`

**主键下划线仍是 `len(name)*15`**（ASCII 也按全角算，下划线偏宽）—— 这是历史口径，
改成 `text_w` 会动已提交的 golden，属另一件事。

## 坐标精度：两条路径会差 0.1px（不是 bug）

`from-ddl --detail` 产出的局部图规格，节点坐标被 `round(x, 1)` 截到一位小数；
而 `from-ddl`（不带 `--detail`）产出的总图规格保留全精度。于是同一份 schema：

- `gen 总图规格` 与 `detail 局部规格 --view global` 的产物**尺寸、自检完全相同**，
  但个别数字会差 0.1px（例：`y="144.6"` vs `y="144.5"`）。

这是**规格精度差异，不是渲染分叉** —— 两套渲染器在同一套坐标下逐字节一致，
回归第 7 组有断言锁着（`gen 与 detail --view global 在同一坐标下 SVG 逐字节一致`）。

要两条路径完全对齐，就别混用：`--detail` 出的规格一路走 `detail` / `views` / `entities`，
不带 `--detail` 的规格走 `gen`。

## 属性自动排位的规模边界

默认间距 480×380、3 列网格（`scripts/attr_layout_bench.py` 可复现）：

| 实体数 | 每实体 2~10 属性 | 每实体 12 属性 |
|---|---|---|
| 1~12 | 四项自检全 0 | 需加大间距（`--gap 620` 即过） |

12 个 120×40 的椭圆绕一圈直径约 550px —— 间距不足时相邻实体的属性环必然重叠，那是
**空间不够**，不是排法有问题。同理，一个实体挂 12 个椭圆，图本身也不好看。
