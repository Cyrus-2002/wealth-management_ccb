# 建行理财推荐系统引擎：架构与契约设计

> **文档状态：v1.0.0，契约冻结**  
> **项目定位：个人学习演示，本地单机运行**  
> **统一声明：仅供学习演示，不构成投资建议。**  
> 本文中的产品、用户、数值和推荐结果均为虚构示例，不对应真实在售产品，也不代表建设银行或建信理财的官方观点。

---

## 0. 文档目的与冻结范围

本文是数据采集、用户画像生成、推荐引擎、FastAPI 服务、单文件前端五方并行开发的**唯一协作契约**。任何一方不需要了解其他模块的内部实现，只需遵守本文规定的文件、字段、枚举、接口、过滤顺序和评分口径。

### 0.1 已冻结的技术边界

- 后端使用 Python + FastAPI；前端为 `web/index.html` 单文件页面，无前端构建流程。
- 数据使用 UTF-8 JSON 文件；不使用数据库、缓存服务、消息队列或微服务。
- 产品公开信息来自中国理财网、建设银行官网、建信理财官网的公开披露页面；采集失败时使用内置样本。
- 用户画像全部由脚本模拟，不采集真实个人信息。
- 不包含登录、注册、权限体系、真实风险测评、真实交易、购买、赎回或资金流转。
- 推荐结果是可解释的规则演示，不预测收益，不承诺本金安全。

### 0.2 契约变更规则

1. v1.0.0 中所有字段名、字段类型、必填性、枚举值、接口路径和硬过滤顺序均冻结。
2. 所有 JSON 对象必须包含本文定义的键；允许为 `null` 的字段也必须保留键，不得省略。
3. 不得以“兼容”为由静默改名字段、改变单位或复用字段表达其他含义。
4. 若确需破坏性变更，必须升级 `schema_version` 和 API 主版本；不得在 v1 中悄悄扩展业务字段。
5. 各模块可以自行决定内部函数和类，但不得改变本文的可观察行为。

### 0.3 全局常量

| 常量 | 固定值 |
|---|---|
| `schema_version` | `1.0.0` |
| API 前缀 | `/api/v1` |
| 统一声明 | `仅供学习演示，不构成投资建议。` |
| 金额单位 | 人民币元 |
| 业绩比较基准数值单位 | 百分数，例如 `2.8` 表示 `2.8%` |
| 默认推荐数量 | 5 |
| 最低演示产品总数 | 12 |
| 公开快照过期阈值 | 168 小时，可配置；过期仅告警，不阻断演示 |

---

## 1. 总体架构与模块划分

### 1.1 数据流

```text
公开披露页面 ──> 采集与标准化 ──> data/products.json ──┐
                                                       ├─> JSON 仓储 ──> 推荐引擎 ──> FastAPI ──> index.html
内置最小产品样本 ──────────────────────────────────────┘        ▲
模拟用户脚本 ──> data/users.json ────────────────────────────────┘
内置最小用户样本 ──> 用户文件缺失或损坏时降级
```

采集模块只负责生产符合契约的产品文件；推荐引擎只接收通过校验的产品和用户对象；服务层负责文件加载、降级、接口和持久化风险测评结果；展示层只消费 API，不自行实现推荐规则。

### 1.2 目录结构

```text
ccb-wealth-recommendation/
├── collector/
│   ├── sources/                  # 各公开来源的页面读取与原始字段提取
│   ├── normalize.py              # 公开字段到产品契约的统一转换与校验
│   └── generate_users.py         # 模拟用户画像生成
├── engine/
│   ├── recall.py                 # 适当性及可推荐性硬过滤
│   ├── scoring.py                # 五维评分、权重和排序
│   ├── reasons.py                # 推荐理由与命中规则生成
│   └── engine.py                 # 召回、评分、解释的编排入口
├── service/
│   ├── main.py                   # FastAPI 应用装配与单页托管
│   ├── routers.py                # v1 API 路由和参数校验
│   ├── schemas.py                # API 与文件契约的结构校验
│   └── repository.py             # JSON 加载、样本降级和测评结果写回
├── web/
│   └── index.html                # 页面结构、样式和 API 交互的唯一前端文件
├── data/
│   ├── products.json             # 最近一次通过校验的公开产品快照
│   ├── users.json                # 当前模拟用户及风险测评结果
│   └── fallback/
│       ├── products.min.json     # 随项目提供的虚构最小产品样本
│       └── users.min.json        # 随项目提供的虚构最小用户样本
├── config/
│   └── recommendation.json       # 推荐权重等可调参数，不属于业务数据
├── tests/
│   └── contract/                 # 文件契约、API 契约和适当性回归测试
└── docs/
    └── architecture.md           # 本文的随项目副本
```

### 1.3 模块职责与边界

| 层 | 模块 | 一句话职责 | 不允许承担的职责 |
|---|---|---|---|
| 数据层 | `collector/sources` | 分别读取三个公开来源并提取原始公开字段。 | 不猜测缺失风险等级，不直接打分或推荐。 |
| 数据层 | `collector/normalize.py` | 将原始记录转换、去重并校验为统一产品 JSON。 | 不把文本中的预期收益当成实际收益。 |
| 数据层 | `collector/generate_users.py` | 生成确定性格式、无真实个人信息的模拟用户 JSON。 | 不读取真实客户资料。 |
| 数据层 | `data/` | 保存公开快照、当前用户和不可被采集任务覆盖的内置样本。 | 不承担业务计算。 |
| 引擎层 | `engine/recall.py` | 按固定顺序执行数据有效性、在售状态、风险和金额硬过滤。 | 不使用软评分补救硬过滤失败。 |
| 引擎层 | `engine/scoring.py` | 对通过硬过滤的产品计算五维分数并确定性排序。 | 不修改适当性规则。 |
| 引擎层 | `engine/reasons.py` | 仅使用用户、产品及评分结果中的已有值生成解释。 | 不生成收益承诺或虚构产品特点。 |
| 引擎层 | `engine/engine.py` | 编排召回、评分、截断、排除统计和推荐响应数据。 | 不处理 HTTP 和文件读写。 |
| 服务层 | `service/repository.py` | 校验并加载 JSON、执行样本合并降级、原子写回用户测评。 | 不实现推荐评分。 |
| 服务层 | `service/schemas.py` | 在系统边界校验文件与 API 数据是否符合冻结契约。 | 不静默填补虚构公开数据。 |
| 服务层 | `service/routers.py` | 提供四个 v1 接口并统一成功、错误响应。 | 不在路由中复制引擎规则。 |
| 服务层 | `service/main.py` | 组装应用并托管 `/` 对应的单文件页面。 | 不引入独立前端服务。 |
| 展示层 | `web/index.html` | 展示用户、产品、测评和推荐结果并明确显示数据状态与声明。 | 不在浏览器中重新计算风险或分数。 |
| 配置 | `config/recommendation.json` | 保存五项可调权重和快照过期阈值。 | 不允许关闭风险、状态、金额等硬过滤。 |
| 验证 | `tests/contract` | 用固定样例验证跨模块契约和核心适当性不变量。 | 不依赖外部网站持续可访问。 |

### 1.4 文件所有权

| 文件 | 唯一写入方 | 读取方 | 说明 |
|---|---|---|---|
| `data/products.json` | 采集/标准化模块 | 服务仓储 | 仅当完整快照通过校验后替换旧文件。 |
| `data/users.json` | 用户生成脚本、风险测评接口 | 服务仓储 | 测评只修改目标用户的三个测评相关字段。 |
| `data/fallback/products.min.json` | 项目维护者 | 服务仓储 | 采集脚本不得覆盖。 |
| `data/fallback/users.min.json` | 项目维护者 | 服务仓储 | 测评接口不得直接修改内置样本。 |
| `config/recommendation.json` | 本地演示者 | 推荐引擎 | 权重异常时回退默认值并产生告警。 |

---

## 2. 数据契约（冻结）

### 2.1 通用 JSON 约定

- 文件和 HTTP 均使用 UTF-8；JSON 中不写注释。
- 字段名统一使用英文 `snake_case`；界面文案、推荐理由和错误消息使用中文。
- 时间使用带时区的 RFC 3339 字符串，例如 `2026-12-14T10:00:00+08:00`；不得使用无时区时间。
- 金额使用 JSON `number`，单位为人民币元，不乘一万；例如 `100000` 表示 100,000 元。
- 金额必须大于等于 0；评分、基准和金额不得出现 `NaN` 或无穷值。
- 天数使用非负整数；`term_days` 在固定期限产品中必须为正整数。
- 产品和用户代码均为字符串，必须保留前导零；不得转为数字。
- `null` 只表示本文明确允许为空的情况，不等于 0、空字符串或“未披露”以外的任何推测。
- 所有文件使用相同外层信封：`schema_version`、`generated_at`、`disclaimer`、`items`。

### 2.2 理财产品 Schema

#### 2.2.1 字段表

下表中的键全部为**必现键**；“可空”只说明值可以为 `null`。

| 字段名 | JSON 类型 | 可空 | 含义与约束 | 示例值 |
|---|---|---:|---|---|
| `product_code` | string | 否 | 项目内全局唯一产品代码；公开数据优先取公开产品代码，无产品代码时取公开登记编码，两者均无则不入库；内置样本以 `DEMO-` 开头。 | `DEMO-001` |
| `product_name` | string | 否 | 公开披露或样本中的产品名称，去除首尾空白。 | `演示安享固收180天` |
| `issuer` | string | 否 | 发行机构全称；内置样本使用明确的虚构机构名。 | `示例理财公司` |
| `risk_level` | string | 否 | 产品公开风险等级，严格枚举 `R1`、`R2`、`R3`、`R4`、`R5`，数字越大风险越高。 | `R2` |
| `benchmark_type` | string | 否 | 基准形态：`fixed` 单一数值、`range` 区间、`other` 有其他文字基准但无法数值化、`none` 未披露。 | `range` |
| `benchmark_min` | number | 是 | 年化业绩比较基准下限，单位为百分数；`fixed`/`range` 必填，其余为 `null`。 | `2.3` |
| `benchmark_max` | number | 是 | 年化业绩比较基准上限，单位为百分数；`fixed` 时与下限相同，`range` 时不得小于下限。 | `2.8` |
| `benchmark_display` | string | 是 | 原始或忠实简化的基准展示文本；`fixed`/`range`/`other` 必填，`none` 为 `null`。 | `2.30%–2.80%（年化业绩比较基准，不代表收益承诺）` |
| `term_type` | string | 否 | 期限形态：`fixed` 固定期限、`periodic_open` 定期开放、`open_ended` 开放式。 | `fixed` |
| `term_days` | integer | 是 | 固定期限产品的期限天数；`fixed` 必填且大于 0，其他类型必须为 `null`。 | `180` |
| `min_holding_days` | integer | 否 | 最低资金占用天数；固定期限产品等于 `term_days`，开放式每日可赎时可为 0，定期开放按公开规则取值。 | `180` |
| `open_rule` | string | 否 | 产品期限或开放规则的中文忠实摘要，不添加公开信息之外的承诺。 | `封闭式运作，产品期限为180天，到期前不可赎回（示例）` |
| `min_purchase_amount` | number | 否 | 最低起购金额，人民币元；公开信息缺失时不得猜测。 | `1000` |
| `investment_nature` | string | 否 | 投资性质，严格枚举：`现金管理`、`固收`、`固收+`、`混合`、`权益`。 | `固收` |
| `currency` | string | 否 | 计价币种；v1 仅允许 `CNY`。 | `CNY` |
| `sale_status` | string | 否 | 销售状态：`on_sale` 在售、`paused` 暂停、`sold_out` 售罄、`closed` 结束。 | `on_sale` |
| `source_type` | string | 否 | 数据来源：`public` 公开采集、`builtin` 内置虚构样本。 | `builtin` |
| `source_name` | string | 否 | 来源名称；公开数据为 `中国理财网`、`建设银行官网`、`建信理财官网`，样本固定为 `内置样本`。 | `内置样本` |
| `source_url` | string | 是 | 公开详情页或披露页 URL；内置样本固定为 `null`，不得伪造公开链接。 | `null` |
| `collected_at` | string | 是 | 公开记录的采集时间；内置样本固定为 `null`。 | `null` |

#### 2.2.2 完整产品文件示例

```json
{
  "schema_version": "1.0.0",
  "generated_at": "2026-12-14T09:00:00+08:00",
  "disclaimer": "仅供学习演示，不构成投资建议。",
  "items": [
    {
      "product_code": "DEMO-001",
      "product_name": "演示安享固收180天",
      "issuer": "示例理财公司",
      "risk_level": "R2",
      "benchmark_type": "range",
      "benchmark_min": 2.3,
      "benchmark_max": 2.8,
      "benchmark_display": "2.30%–2.80%（年化业绩比较基准，不代表收益承诺）",
      "term_type": "fixed",
      "term_days": 180,
      "min_holding_days": 180,
      "open_rule": "封闭式运作，产品期限为180天，到期前不可赎回（示例）",
      "min_purchase_amount": 1000,
      "investment_nature": "固收",
      "currency": "CNY",
      "sale_status": "on_sale",
      "source_type": "builtin",
      "source_name": "内置样本",
      "source_url": null,
      "collected_at": null
    }
  ]
}
```

#### 2.2.3 校验与标准化规则

1. `product_code` 在最终加载集合中必须唯一；重复时保留 `collected_at` 最新者，时间相同按来源优先级 `中国理财网 > 建设银行官网 > 建信理财官网`，内置样本永远不与公开产品争夺同一代码。
2. `R1–R5` 必须来自公开披露或样本人工设定，不允许由投资性质反推。
3. `benchmark_type=fixed` 时两个数值均必填且相等；`range` 时均必填且 `0 <= benchmark_min <= benchmark_max`；`other` 时数值均为 `null` 但展示文本必填；`none` 时三者中数值与文本均为 `null`。
4. `fixed` 产品必须满足 `term_days = min_holding_days`；其他期限类型的 `term_days` 必须为 `null`。
5. 公开记录若缺少产品代码、名称、机构、风险等级、期限规则、起购金额或投资性质，则标记无效并记录原因，不得用常识补造。
6. 对不能可靠映射到五个 `investment_nature` 枚举的公开类别，采集端应排除并记录，不自行增加第六类。
7. `source_type=public` 时，`source_url` 必须为公开 HTTP/HTTPS 地址，`collected_at` 必须有时区；`source_type=builtin` 时两者必须为 `null`，且 `source_name` 必须与来源类型匹配。
8. 数值化基准只用于相对比较；界面必须同时保留“业绩比较基准不代表实际收益或收益承诺”的说明。

### 2.3 用户画像 Schema

#### 2.3.1 字段表

| 字段名 | JSON 类型 | 可空 | 含义与约束 | 示例值 |
|---|---|---:|---|---|
| `user_id` | string | 否 | 模拟用户唯一 ID，建议格式 `U` 加三位序号。 | `U001` |
| `display_name` | string | 否 | 虚构展示名，不使用真实姓名或证件信息。 | `演示用户001` |
| `risk_level` | string | 否 | 当前风险测评等级，严格枚举 `C1`、`C2`、`C3`、`C4`、`C5`。 | `C3` |
| `available_amount` | number | 否 | 本次演示可投资金额，人民币元，必须大于等于 0。 | `100000` |
| `term_preference` | string | 否 | 期限偏好：`any` 不限、`short` 短期、`medium` 中期、`long` 长期；区间见评分章节。 | `medium` |
| `investment_goal` | string | 否 | 投资目标：`流动性管理`、`稳健增值`、`均衡配置`、`长期增值`。 | `稳健增值` |
| `assessment_score` | integer | 是 | 最近一次演示问卷总分，范围 5–20；尚未做过问卷的模拟用户可为 `null`。 | `12` |
| `assessed_at` | string | 是 | 最近一次演示问卷提交时间；与 `assessment_score` 必须同时为 `null` 或同时有值。 | `2026-12-14T09:30:00+08:00` |

> 模拟用户可以直接带有初始 `risk_level`，以便未提交问卷时也能演示推荐；提交问卷后仅覆盖 `risk_level`、`assessment_score`、`assessed_at`，其他画像字段不变。

#### 2.3.2 完整用户文件示例

```json
{
  "schema_version": "1.0.0",
  "generated_at": "2026-12-14T09:00:00+08:00",
  "disclaimer": "仅供学习演示，不构成投资建议。",
  "items": [
    {
      "user_id": "U001",
      "display_name": "演示用户001",
      "risk_level": "C3",
      "available_amount": 100000,
      "term_preference": "medium",
      "investment_goal": "稳健增值",
      "assessment_score": 12,
      "assessed_at": "2026-12-14T09:30:00+08:00"
    },
    {
      "user_id": "U002",
      "display_name": "演示用户002",
      "risk_level": "C1",
      "available_amount": 5000,
      "term_preference": "short",
      "investment_goal": "流动性管理",
      "assessment_score": null,
      "assessed_at": null
    }
  ]
}
```

#### 2.3.3 用户校验规则

- `user_id` 必须唯一；重复 ID 的整个运行时文件视为无效并触发用户样本降级。
- `available_amount=0` 是合法画像，但通常不会通过任何起购金额大于 0 的产品过滤。
- 风险等级与风险承受能力的对应仅采用数字序：`C1 < C2 < C3 < C4 < C5`。
- 用户数据只能由模拟脚本或演示问卷生成，不提供导入真实客户信息的接口。

### 2.4 推荐结果 Schema

#### 2.4.1 推荐响应数据字段

| 字段名 | 类型 | 含义 |
|---|---|---|
| `user_id` | string | 被推荐用户 ID。 |
| `risk_level` | string | 本次计算使用的用户 C 等级快照。 |
| `generated_at` | string | 推荐生成时间，带时区。 |
| `limit` | integer | 本次实际采用的返回上限。 |
| `candidate_count` | integer | 本次进入引擎的产品总数，包含随后被硬过滤排除的产品。 |
| `eligible_count` | integer | 通过全部硬过滤的产品数，截断前的数量。 |
| `excluded_summary` | array | 按首个失败规则统计的排除数量，固定包含四个排除规则。 |
| `items` | array | 按 `rank` 升序排列的推荐项，可以为空数组。 |
| `result_message` | string | 中文结果说明；无结果时说明没有符合硬条件的产品。 |
| `data_meta` | object | 本次所用产品数据的来源、数量和降级状态，结构见 2.5。 |

`excluded_summary` 的每项固定为：

| 字段名 | 类型 | 含义 |
|---|---|---|
| `rule_id` | string | `INVALID_REQUIRED_DATA`、`NOT_ON_SALE`、`RISK_ABOVE_USER`、`INSUFFICIENT_AMOUNT` 之一。 |
| `count` | integer | 按硬过滤顺序首次命中该失败规则的产品数，可等于 0。 |

必须始终满足 `candidate_count = eligible_count + excluded_summary 四项 count 之和`。服务正常加载路径中，`candidate_count` 还必须等于 `data_meta.product_count`。

#### 2.4.2 推荐项字段

| 字段名 | 类型 | 含义 |
|---|---|---|
| `rank` | integer | 从 1 开始的展示名次。 |
| `product` | object | 完整产品对象，字段与 2.2 完全一致。 |
| `score` | number | 0–100 的总分，保留两位小数的数值语义。 |
| `score_breakdown` | object | 固定五个评分维度，每项包含 `raw_score`、`weight`、`weighted_points`。 |
| `recommendation_reasons` | array[string] | 2–5 条中文推荐理由，只能引用已有字段或本文定义的确定性派生结果。 |
| `matched_rules` | array[object] | 已通过硬规则及被触发的加分解释规则，按本文规定顺序排列。 |

每个 `score_breakdown` 维度对象的结构为：

| 字段名 | 类型 | 含义 |
|---|---|---|
| `raw_score` | number | 该维度 0–1 的原始分。 |
| `weight` | number | 本次实际生效权重，五项之和为 1。 |
| `weighted_points` | number | `100 × raw_score × weight`，即该维度对总分的贡献。 |

`matched_rules` 每项结构为：

| 字段名 | 类型 | 含义 |
|---|---|---|
| `rule_id` | string | 本文冻结的规则 ID。 |
| `rule_type` | string | `hard_filter` 或 `score`。 |
| `description` | string | 与当前用户和产品字段一致的中文说明。 |

#### 2.4.3 完整推荐数据示例

以下是推荐接口 `data` 部分的完整对象示例；HTTP 外层信封见 3.6。

```json
{
  "user_id": "U001",
  "risk_level": "C3",
  "generated_at": "2026-12-14T10:05:00+08:00",
  "limit": 1,
  "candidate_count": 12,
  "eligible_count": 4,
  "excluded_summary": [
    {
      "rule_id": "INVALID_REQUIRED_DATA",
      "count": 0
    },
    {
      "rule_id": "NOT_ON_SALE",
      "count": 1
    },
    {
      "rule_id": "RISK_ABOVE_USER",
      "count": 5
    },
    {
      "rule_id": "INSUFFICIENT_AMOUNT",
      "count": 2
    }
  ],
  "items": [
    {
      "rank": 1,
      "product": {
        "product_code": "DEMO-001",
        "product_name": "演示安享固收180天",
        "issuer": "示例理财公司",
        "risk_level": "R2",
        "benchmark_type": "range",
        "benchmark_min": 2.3,
        "benchmark_max": 2.8,
        "benchmark_display": "2.30%–2.80%（年化业绩比较基准，不代表收益承诺）",
        "term_type": "fixed",
        "term_days": 180,
        "min_holding_days": 180,
        "open_rule": "封闭式运作，产品期限为180天，到期前不可赎回（示例）",
        "min_purchase_amount": 1000,
        "investment_nature": "固收",
        "currency": "CNY",
        "sale_status": "on_sale",
        "source_type": "builtin",
        "source_name": "内置样本",
        "source_url": null,
        "collected_at": null
      },
      "score": 94.0,
      "score_breakdown": {
        "risk_fit": {
          "raw_score": 0.9,
          "weight": 0.3,
          "weighted_points": 27.0
        },
        "term_fit": {
          "raw_score": 1.0,
          "weight": 0.25,
          "weighted_points": 25.0
        },
        "goal_fit": {
          "raw_score": 1.0,
          "weight": 0.2,
          "weighted_points": 20.0
        },
        "benchmark_fit": {
          "raw_score": 0.8,
          "weight": 0.15,
          "weighted_points": 12.0
        },
        "purchase_fit": {
          "raw_score": 1.0,
          "weight": 0.1,
          "weighted_points": 10.0
        }
      },
      "recommendation_reasons": [
        "产品风险等级 R2，不高于您的风险测评等级 C3，符合适当性要求。",
        "起购金额为 1,000 元，不超过您的可投资金额 100,000 元。",
        "产品期限为 180 天，符合您的中期（91–365 天）期限偏好。",
        "产品投资性质为“固收”，与您的“稳健增值”目标相匹配。",
        "产品披露的业绩比较基准为“2.30%–2.80%（年化业绩比较基准，不代表收益承诺）”，仅作展示，不代表实际收益。"
      ],
      "matched_rules": [
        {
          "rule_id": "DATA_VALID",
          "rule_type": "hard_filter",
          "description": "产品必填字段完整且通过契约校验。"
        },
        {
          "rule_id": "PRODUCT_ON_SALE",
          "rule_type": "hard_filter",
          "description": "产品当前状态为在售。"
        },
        {
          "rule_id": "RISK_WITHIN_LIMIT",
          "rule_type": "hard_filter",
          "description": "产品风险等级 R2 不高于用户测评等级 C3。"
        },
        {
          "rule_id": "AMOUNT_AFFORDABLE",
          "rule_type": "hard_filter",
          "description": "产品起购金额 1,000 元不超过可投资金额 100,000 元。"
        },
        {
          "rule_id": "TERM_PREFERENCE_MATCH",
          "rule_type": "score",
          "description": "产品期限符合用户的中期期限偏好。"
        },
        {
          "rule_id": "INVESTMENT_GOAL_MATCH",
          "rule_type": "score",
          "description": "产品投资性质“固收”与“稳健增值”目标匹配。"
        },
        {
          "rule_id": "BENCHMARK_RELATIVE_HIGH",
          "rule_type": "score",
          "description": "产品业绩比较基准相对评分不低于 0.8；基准不代表实际收益。"
        },
        {
          "rule_id": "LOW_PURCHASE_BURDEN",
          "rule_type": "score",
          "description": "产品起购金额不超过用户可投资金额的 10%。"
        }
      ]
    }
  ],
  "result_message": "已按适当性规则筛选，返回 1 项推荐。",
  "data_meta": {
    "mode": "mixed",
    "schema_version": "1.0.0",
    "product_count": 12,
    "public_count": 3,
    "builtin_count": 9,
    "latest_collected_at": "2026-12-13T18:00:00+08:00",
    "is_stale": false,
    "warnings": [
      "有效公开产品不足 12 个，已使用内置虚构样本补足演示数据。"
    ]
  }
}
```

### 2.5 数据状态 `data_meta` Schema

| 字段名 | 类型 | 含义 |
|---|---|---|
| `mode` | string | `public` 仅公开数据、`mixed` 公开加内置样本、`fallback` 仅内置样本。 |
| `schema_version` | string | 当前文件契约版本，v1 固定 `1.0.0`。 |
| `product_count` | integer | 合并去重后实际参与加载的产品总数。 |
| `public_count` | integer | 其中 `source_type=public` 的数量。 |
| `builtin_count` | integer | 其中 `source_type=builtin` 的数量。 |
| `latest_collected_at` | string/null | 公开产品中最新的 `collected_at`；无公开产品时为 `null`。 |
| `is_stale` | boolean | 最新公开采集时间距当前超过过期阈值时为 `true`；无公开数据时固定为 `false`。 |
| `warnings` | array[string] | 中文降级、过期、配置回退等告警；正常时为空数组。 |

---

## 3. API 契约（冻结）

### 3.1 通用约定

- Base URL 由本地运行环境决定，所有业务路径以 `/api/v1` 开头。
- 请求和响应均为 `application/json; charset=utf-8`；GET 无请求体。
- 成功 HTTP 状态：GET 为 200，提交风险测评成功为 200。
- 所有成功与错误响应均含顶层 `code`、`message`、`data`、`disclaimer`。
- 成功时 `code=0`、`message=成功`；失败时 `data=null`，`message` 为中文可读原因。
- 不向前端返回堆栈、服务器路径或内部异常文本。

统一成功信封：

```json
{
  "code": 0,
  "message": "成功",
  "data": {},
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

统一错误信封示例：

```json
{
  "code": 40401,
  "message": "用户不存在：U999",
  "data": null,
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

### 3.2 接口总览

| 接口 | 方法 | 路径 | 用途 |
|---|---|---|---|
| 获取用户列表 | GET | `/api/v1/users` | 返回全部模拟用户，供页面选择。 |
| 获取产品列表 | GET | `/api/v1/products` | 分页查看合并降级后的产品，不执行个性化推荐。 |
| 提交风险测评 | POST | `/api/v1/users/{user_id}/risk-assessment` | 计算并写回 C1–C5，返回更新后的用户。 |
| 获取个性化推荐 | GET | `/api/v1/users/{user_id}/recommendations` | 执行适当性过滤、评分和解释。 |

### 3.3 获取用户列表

**请求**

```text
GET /api/v1/users
```

无路径参数、查询参数和请求体。按 `user_id` 升序返回全部模拟用户，不分页。

**完整响应示例**

```json
{
  "code": 0,
  "message": "成功",
  "data": {
    "source": "runtime",
    "total": 2,
    "items": [
      {
        "user_id": "U001",
        "display_name": "演示用户001",
        "risk_level": "C3",
        "available_amount": 100000,
        "term_preference": "medium",
        "investment_goal": "稳健增值",
        "assessment_score": 12,
        "assessed_at": "2026-12-14T09:30:00+08:00"
      },
      {
        "user_id": "U002",
        "display_name": "演示用户002",
        "risk_level": "C1",
        "available_amount": 5000,
        "term_preference": "short",
        "investment_goal": "流动性管理",
        "assessment_score": null,
        "assessed_at": null
      }
    ]
  },
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

`data.source` 仅允许：

- `runtime`：成功读取 `data/users.json`。
- `fallback`：运行时用户文件缺失或无效，正在只读使用 `users.min.json`。

### 3.4 获取产品列表

**请求示例**

```text
GET /api/v1/products?risk_level=R2&investment_nature=固收&keyword=演示&page=1&page_size=1
```

**查询参数**

| 参数 | 必填 | 类型/默认值 | 规则 |
|---|---:|---|---|
| `risk_level` | 否 | string | 精确匹配 `R1`–`R5`；这里只是产品筛选，不代表用户适当性。 |
| `investment_nature` | 否 | string | 精确匹配五个中文投资性质枚举之一。 |
| `keyword` | 否 | string，默认空 | 去除首尾空白后，对产品名称、产品代码、发行机构做不区分英文大小写的包含匹配。 |
| `page` | 否 | integer，默认 1 | 大于等于 1；超出末页时返回空 `items`，不报错。 |
| `page_size` | 否 | integer，默认 20 | 1–100。 |

多个筛选条件按 AND 组合；排序固定为 `product_code` 升序。响应中的 `total` 是筛选后的数量，`data_meta.product_count` 是筛选前实际加载的总数量，两者不得混用。

**完整响应示例**

```json
{
  "code": 0,
  "message": "成功",
  "data": {
    "page": 1,
    "page_size": 1,
    "total": 1,
    "items": [
      {
        "product_code": "DEMO-001",
        "product_name": "演示安享固收180天",
        "issuer": "示例理财公司",
        "risk_level": "R2",
        "benchmark_type": "range",
        "benchmark_min": 2.3,
        "benchmark_max": 2.8,
        "benchmark_display": "2.30%–2.80%（年化业绩比较基准，不代表收益承诺）",
        "term_type": "fixed",
        "term_days": 180,
        "min_holding_days": 180,
        "open_rule": "封闭式运作，产品期限为180天，到期前不可赎回（示例）",
        "min_purchase_amount": 1000,
        "investment_nature": "固收",
        "currency": "CNY",
        "sale_status": "on_sale",
        "source_type": "builtin",
        "source_name": "内置样本",
        "source_url": null,
        "collected_at": null
      }
    ],
    "data_meta": {
      "mode": "mixed",
      "schema_version": "1.0.0",
      "product_count": 12,
      "public_count": 3,
      "builtin_count": 9,
      "latest_collected_at": "2026-12-13T18:00:00+08:00",
      "is_stale": false,
      "warnings": [
        "有效公开产品不足 12 个，已使用内置虚构样本补足演示数据。"
      ]
    }
  },
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

### 3.5 提交风险测评

> 本问卷只是演示 C1–C5 映射规则，不是金融机构认可的正式风险测评，也不得用于真实投资适当性判断。

#### 3.5.1 固定问卷与计分

每题必须且只能选择一个选项；A=1 分、B=2 分、C=3 分、D=4 分，五题总分 5–20。

| `question_id` | 中文题目 | A | B | C | D |
|---|---|---|---|---|---|
| `q1` | 您可接受的最长投资期限是？ | 30天以内 | 31–180天 | 181–365天 | 1年以上 |
| `q2` | 演示情境下，您可接受的最大账面亏损是？ | 不接受亏损 | 5%以内 | 5%–15% | 15%以上 |
| `q3` | 您对理财产品的了解程度是？ | 几乎不了解 | 了解少量基础概念 | 了解多类产品及风险 | 熟悉各类产品及波动 |
| `q4` | 您对这笔演示资金的流动性要求是？ | 随时可用 | 可能短期使用 | 可中期不用 | 可长期不用 |
| `q5` | 若演示产品短期明显下跌，您的倾向是？ | 立即全部退出 | 先退出大部分 | 观察后再决定 | 能承受波动并长期持有 |

总分映射固定如下：

| 总分 | 返回等级 |
|---:|---|
| 5–7 | `C1` |
| 8–10 | `C2` |
| 11–13 | `C3` |
| 14–16 | `C4` |
| 17–20 | `C5` |

#### 3.5.2 请求

```text
POST /api/v1/users/U001/risk-assessment
Content-Type: application/json
```

```json
{
  "answers": [
    {
      "question_id": "q1",
      "option_id": "C"
    },
    {
      "question_id": "q2",
      "option_id": "B"
    },
    {
      "question_id": "q3",
      "option_id": "C"
    },
    {
      "question_id": "q4",
      "option_id": "B"
    },
    {
      "question_id": "q5",
      "option_id": "B"
    }
  ]
}
```

请求必须恰好包含 `q1`–`q5` 各一次，`option_id` 只能为大写 `A`、`B`、`C`、`D`。数组顺序不影响分数；缺题、重题、未知题目或选项均返回 42201，不得部分计分。

上例得分为 `3 + 2 + 3 + 2 + 2 = 12`，映射为 `C3`。

#### 3.5.3 完整响应示例

```json
{
  "code": 0,
  "message": "成功",
  "data": {
    "user_id": "U001",
    "total_score": 12,
    "risk_level": "C3",
    "assessed_at": "2026-12-14T10:00:00+08:00",
    "user": {
      "user_id": "U001",
      "display_name": "演示用户001",
      "risk_level": "C3",
      "available_amount": 100000,
      "term_preference": "medium",
      "investment_goal": "稳健增值",
      "assessment_score": 12,
      "assessed_at": "2026-12-14T10:00:00+08:00"
    }
  },
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

#### 3.5.4 写回规则

1. 服务更新目标用户的 `risk_level`、`assessment_score`、`assessed_at`，其余字段原样保留。
2. 若当前使用 `runtime` 用户文件，校验完整用户列表后原子替换 `data/users.json`，并同步更新文件 `generated_at`。
3. 若当前因运行时文件缺失或损坏使用 `fallback`，先以当前内置用户列表创建运行时用户文件，再应用本次修改；绝不修改 `users.min.json`。
4. 写回失败时不伪装成功，返回 50001；内存中的结果也不得被当作已持久化结果展示。

### 3.6 获取个性化推荐

**请求**

```text
GET /api/v1/users/U001/recommendations?limit=1
```

| 参数 | 位置 | 必填 | 规则 |
|---|---|---:|---|
| `user_id` | path | 是 | 必须存在于当前用户集合。 |
| `limit` | query | 否 | 整数，默认 5，范围 1–20；仅限制返回条数，不改变合格产品总数。 |

推荐必须使用提交时该用户的最新 `risk_level`。不接受请求方直接传入风险等级来绕过用户画像，也不提供关闭硬过滤的参数。

**完整响应示例**

```json
{
  "code": 0,
  "message": "成功",
  "data": {
    "user_id": "U001",
    "risk_level": "C3",
    "generated_at": "2026-12-14T10:05:00+08:00",
    "limit": 1,
    "candidate_count": 12,
    "eligible_count": 4,
    "excluded_summary": [
      {
        "rule_id": "INVALID_REQUIRED_DATA",
        "count": 0
      },
      {
        "rule_id": "NOT_ON_SALE",
        "count": 1
      },
      {
        "rule_id": "RISK_ABOVE_USER",
        "count": 5
      },
      {
        "rule_id": "INSUFFICIENT_AMOUNT",
        "count": 2
      }
    ],
    "items": [
      {
        "rank": 1,
        "product": {
          "product_code": "DEMO-001",
          "product_name": "演示安享固收180天",
          "issuer": "示例理财公司",
          "risk_level": "R2",
          "benchmark_type": "range",
          "benchmark_min": 2.3,
          "benchmark_max": 2.8,
          "benchmark_display": "2.30%–2.80%（年化业绩比较基准，不代表收益承诺）",
          "term_type": "fixed",
          "term_days": 180,
          "min_holding_days": 180,
          "open_rule": "封闭式运作，产品期限为180天，到期前不可赎回（示例）",
          "min_purchase_amount": 1000,
          "investment_nature": "固收",
          "currency": "CNY",
          "sale_status": "on_sale",
          "source_type": "builtin",
          "source_name": "内置样本",
          "source_url": null,
          "collected_at": null
        },
        "score": 94.0,
        "score_breakdown": {
          "risk_fit": {
            "raw_score": 0.9,
            "weight": 0.3,
            "weighted_points": 27.0
          },
          "term_fit": {
            "raw_score": 1.0,
            "weight": 0.25,
            "weighted_points": 25.0
          },
          "goal_fit": {
            "raw_score": 1.0,
            "weight": 0.2,
            "weighted_points": 20.0
          },
          "benchmark_fit": {
            "raw_score": 0.8,
            "weight": 0.15,
            "weighted_points": 12.0
          },
          "purchase_fit": {
            "raw_score": 1.0,
            "weight": 0.1,
            "weighted_points": 10.0
          }
        },
        "recommendation_reasons": [
          "产品风险等级 R2，不高于您的风险测评等级 C3，符合适当性要求。",
          "起购金额为 1,000 元，不超过您的可投资金额 100,000 元。",
          "产品期限为 180 天，符合您的中期（91–365 天）期限偏好。",
          "产品投资性质为“固收”，与您的“稳健增值”目标相匹配。",
          "产品披露的业绩比较基准为“2.30%–2.80%（年化业绩比较基准，不代表收益承诺）”，仅作展示，不代表实际收益。"
        ],
        "matched_rules": [
          {
            "rule_id": "DATA_VALID",
            "rule_type": "hard_filter",
            "description": "产品必填字段完整且通过契约校验。"
          },
          {
            "rule_id": "PRODUCT_ON_SALE",
            "rule_type": "hard_filter",
            "description": "产品当前状态为在售。"
          },
          {
            "rule_id": "RISK_WITHIN_LIMIT",
            "rule_type": "hard_filter",
            "description": "产品风险等级 R2 不高于用户测评等级 C3。"
          },
          {
            "rule_id": "AMOUNT_AFFORDABLE",
            "rule_type": "hard_filter",
            "description": "产品起购金额 1,000 元不超过可投资金额 100,000 元。"
          },
          {
            "rule_id": "TERM_PREFERENCE_MATCH",
            "rule_type": "score",
            "description": "产品期限符合用户的中期期限偏好。"
          },
          {
            "rule_id": "INVESTMENT_GOAL_MATCH",
            "rule_type": "score",
            "description": "产品投资性质“固收”与“稳健增值”目标匹配。"
          },
          {
            "rule_id": "BENCHMARK_RELATIVE_HIGH",
            "rule_type": "score",
            "description": "产品业绩比较基准相对评分不低于 0.8；基准不代表实际收益。"
          },
          {
            "rule_id": "LOW_PURCHASE_BURDEN",
            "rule_type": "score",
            "description": "产品起购金额不超过用户可投资金额的 10%。"
          }
        ]
      }
    ],
    "result_message": "已按适当性规则筛选，返回 1 项推荐。",
    "data_meta": {
      "mode": "mixed",
      "schema_version": "1.0.0",
      "product_count": 12,
      "public_count": 3,
      "builtin_count": 9,
      "latest_collected_at": "2026-12-13T18:00:00+08:00",
      "is_stale": false,
      "warnings": [
        "有效公开产品不足 12 个，已使用内置虚构样本补足演示数据。"
      ]
    }
  },
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

**无合格产品不是接口异常**：仍返回 HTTP 200，`items=[]`，`eligible_count=0`，`result_message` 固定为 `暂无符合风险、在售状态和起购金额要求的产品。`；四个排除统计仍如实返回。

### 3.7 错误码契约

| HTTP 状态 | `code` | 触发场景 |
|---:|---:|---|
| 400 | 40001 | 查询参数格式、枚举、分页或 `limit` 不合法。 |
| 404 | 40401 | `user_id` 不存在。 |
| 422 | 42201 | 风险问卷缺题、重题、题目或选项未知、请求体结构错误。 |
| 500 | 50001 | 用户测评结果无法持久化。 |
| 503 | 50301 | 公开数据与内置产品样本均无法形成有效产品集合。 |
| 503 | 50302 | 运行时用户与内置用户样本均不可用，且请求依赖用户数据。 |

参数错误响应完整示例：

```json
{
  "code": 40001,
  "message": "limit 必须是 1 到 20 之间的整数。",
  "data": null,
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

---

## 4. 推荐引擎设计

### 4.1 输入、输出与计算顺序

**输入**：当前用户对象、已按数据降级策略合并的产品列表、五项权重。  
**输出**：2.4 定义的推荐数据对象，不直接写文件，不依赖 HTTP。

固定计算顺序：

1. 记录 `candidate_count`。
2. 按 4.2 的顺序执行硬过滤，并按**首个失败原因**统计排除。
3. 对所有合格产品计算 `benchmark_fit` 所需的同风险组相对值。
4. 计算其余四个维度、加权和与解释规则。
5. 按总分降序、`product_code` 升序排序。
6. 截取前 `limit` 个，重新生成从 1 开始的 `rank`。
7. 返回结果；不得通过提高分数让任何被硬过滤产品重新进入列表。

### 4.2 召回硬过滤条件清单

将 C、R 等级中的数字分别记为 `c`、`r`。过滤顺序不可调整，因为排除统计依赖该顺序。

| 顺序 | 通过规则 ID | 通过条件 | 首次失败时排除规则 ID | 设计理由 |
|---:|---|---|---|---|
| 1 | `DATA_VALID` | 产品通过 2.2 的全部字段与交叉校验。 | `INVALID_REQUIRED_DATA` | 无可靠风险、金额或期限数据时不可进入推荐。 |
| 2 | `PRODUCT_ON_SALE` | `sale_status == "on_sale"`。 | `NOT_ON_SALE` | 非在售产品只供列表展示，不作为当前可推荐项。 |
| 3 | `RISK_WITHIN_LIMIT` | `r <= c`。 | `RISK_ABOVE_USER` | **核心适当性规则**：产品风险不得高于用户测评等级。 |
| 4 | `AMOUNT_AFFORDABLE` | `min_purchase_amount <= available_amount`。 | `INSUFFICIENT_AMOUNT` | 用户可投资金额必须覆盖最低起购金额。 |

明确不作为硬过滤的条件：

- `term_preference`、`investment_goal`、业绩比较基准和起购金额占比只做软评分。
- 内置样本与公开数据享有相同过滤和评分规则，不因来源额外加分。
- 不根据产品名称猜测风险，不因用户 C5 就默认推荐 R5。
- `benchmark_type=none/other` 不导致排除，只做中性基准分处理。

### 4.3 五维评分与默认权重

总分公式：

**总分 = 100 × Σ（维度原始分 × 生效权重）**

原始分均在 0–1；总分数值四舍五入保留两位。`weighted_points` 是各维度对 100 分制的贡献，显示时保留两位；总分以未逐项四舍五入的贡献求和后再四舍五入，避免显示误差决定排序。

| 维度 | 默认权重 | 是否可调 | 衡量内容 | 权重设计权衡 |
|---|---:|---|---|---|
| `risk_fit` | **0.30** | 是 | 在不越级前提下，产品风险与用户风险等级的距离。 | 适当性首先由硬过滤保证；此项用于避免 C5 用户总被推到 R1 或一味推向 R5，因此权重最高，但绝不能替代硬过滤。 |
| `term_fit` | **0.25** | 是 | 最低资金占用天数与用户期限偏好的匹配。 | 期限错配会直接影响演示体验，故仅低于风险匹配；偏好不是禁令，所以不硬过滤。 |
| `goal_fit` | **0.20** | 是 | 投资性质与流动性、稳健、均衡、长期目标的启发式匹配。 | 提供个性化差异，但目标矩阵是演示假设，因此不赋予支配性权重。 |
| `benchmark_fit` | **0.15** | 是 | 同一产品风险等级内，数值化业绩比较基准中点的相对位置。 | 仅作同风险相对比较，刻意低配，避免诱导“唯收益”或将基准误解为实际收益。 |
| `purchase_fit` | **0.10** | 是 | 起购金额占可投资金额的比例。 | 起购是否可负担已硬过滤，此项只轻微偏好较低资金占用，避免高门槛产品挤占可投资金额。 |
| **合计** | **1.00** | — | — | — |

#### 权重调整约束

- 配置只允许调整五项权重和快照过期阈值，不允许配置“跳过风险过滤”。
- 每项权重必须为 0–1 的有限数值，五项之和允许 0.000001 的浮点误差后等于 1。
- 配置缺失、字段未知或校验失败时使用上表默认值，并向 `data_meta.warnings` 添加 `推荐权重配置无效，已使用默认权重。`。
- 建议调参范围：`risk_fit` 0.25–0.40、`term_fit` 0.15–0.30、`goal_fit` 0.10–0.30、`benchmark_fit` 不高于 0.20、`purchase_fit` 不高于 0.10；建议范围不是运行时额外校验规则。
- API 响应必须返回实际生效权重，不得始终展示默认值。

### 4.4 各维度确定性算法

#### 4.4.1 风险匹配 `risk_fit`

令 `d = c - r`，硬过滤已保证 `d >= 0`：

| `d` | 原始分 |
|---:|---:|
| 0 | 1.00 |
| 1 | 0.90 |
| 2 | 0.75 |
| 3 | 0.60 |
| 4 | 0.40 |

该梯度只表达演示偏好：风险等级接近者略优先，同时允许低风险产品进入高承受能力用户的结果。它不表示低风险产品“不好”，也不表示应尽可能承担风险。

#### 4.4.2 期限匹配 `term_fit`

先确定有效资金占用天数 `h`：

- `term_type=fixed`：`h = term_days`。
- `term_type=periodic_open` 或 `open_ended`：`h = min_holding_days`。

期限偏好与原始分：

| `term_preference` | 中文展示 | 原始分规则 |
|---|---|---|
| `any` | 不限 | 任意合法 `h` 均为 1.00。 |
| `short` | 短期（0–90 天） | `h<=90`：1.00；`91–180`：0.60；`h>180`：0.20。 |
| `medium` | 中期（91–365 天） | `91–365`：1.00；`0–90`：0.75；`366–730`：0.60；`h>730`：0.20。 |
| `long` | 长期（365 天以上） | `h>365`：1.00；`181–365`：0.80；`91–180`：0.60；`0–90`：0.40。 |

中期偏好对更短期限给 0.75 而不是低分，体现较高流动性通常不构成硬冲突；长期偏好对短期产品给较低分，仅表示演示目标匹配较弱。

#### 4.4.3 投资目标匹配 `goal_fit`

下表是固定的演示启发式矩阵，不是金融产品分类标准或真实投资建议：

| 用户 `investment_goal` | 现金管理 | 固收 | 固收+ | 混合 | 权益 |
|---|---:|---:|---:|---:|---:|
| `流动性管理` | 1.00 | 0.75 | 0.35 | 0.20 | 0.10 |
| `稳健增值` | 0.75 | 1.00 | 0.80 | 0.40 | 0.10 |
| `均衡配置` | 0.45 | 0.75 | 1.00 | 0.90 | 0.50 |
| `长期增值` | 0.25 | 0.50 | 0.75 | 0.90 | 1.00 |

风险硬过滤先于矩阵执行。例如，即使“长期增值”和“权益”的矩阵分为 1.00，C1 用户仍不能收到 R4/R5 产品。

#### 4.4.4 业绩比较基准相对分 `benchmark_fit`

1. 仅对通过全部硬过滤的产品计算。
2. 按产品自身 `risk_level` 分组，即 R1 与 R1 比、R2 与 R2 比，不跨风险等级比较。
3. `benchmark_type=fixed/range` 时，基准中点为 `(benchmark_min + benchmark_max) / 2`。
4. 组内至少有两个有效中点且最大值大于最小值时：原始分为 `(本产品中点 - 组内最小中点) / (组内最大中点 - 组内最小中点)`，结果自然位于 0–1。
5. 组内不足两个有效中点，或所有有效中点相同，则这些有数值产品的原始分均为 0.50，避免把“唯一产品”解释成高收益。
6. `benchmark_type=none/other` 的产品固定为 0.50，不参与组内最小值和最大值计算，也不得触发基准高分理由。

该分只描述当前候选快照中的相对位置；候选集变化时分数可以变化，不得对外表述为预期收益率或历史业绩排名。

#### 4.4.5 起购负担 `purchase_fit`

令 `ratio = min_purchase_amount / available_amount`。硬过滤已保证 `0 <= ratio <= 1`；`available_amount=0` 时只有起购金额为 0 的产品可能进入本步骤，此时 `ratio` 定义为 0。

| `ratio` | 原始分 |
|---:|---:|
| `<= 0.01` | 1.00 |
| `> 0.01 且 <= 0.10` | 0.85 |
| `> 0.10 且 <= 0.30` | 0.65 |
| `> 0.30 且 <= 0.50` | 0.50 |
| `> 0.50 且 <= 1.00` | 0.30 |

此项不评价产品价格是否“划算”，只衡量最低起购金额对本次演示可投资金额的占用。

### 4.5 推荐理由生成规则

#### 4.5.1 基本原则

- 每个推荐项必须有 2–5 条理由；顺序固定为风险、金额、期限、目标、基准。
- 风险和金额理由始终生成；期限、目标、基准理由仅在满足对应触发条件时生成。
- 理由只能引用：用户字段、产品字段、本文定义的分数和阈值。不得引用未提供的费率、历史收益、夏普比率、最大回撤、持仓、评级、销量或舆情。
- 禁止出现“保本”“稳赚”“无风险”“保证收益”“预期必达”“最高收益”“最适合您”等承诺或绝对化措辞。
- 理由中的整数金额采用千分位且不显示小数，例如 `1,000 元`；非整数金额最多展示两位小数，不得通过格式化改变实际可负担判断。
- `benchmark_display` 出现时必须同时说明不代表实际收益；免责声明独立展示，不能只在理由末尾出现一次。

#### 4.5.2 理由与命中规则触发表

| 顺序 | 触发条件 | `recommendation_reasons` 固定模板 | 对应 `matched_rules.rule_id` |
|---:|---|---|---|
| 1 | 始终 | `产品风险等级 {product.risk_level}，不高于您的风险测评等级 {user.risk_level}，符合适当性要求。` | `RISK_WITHIN_LIMIT` |
| 2 | 始终 | `起购金额为 {product.min_purchase_amount} 元，不超过您的可投资金额 {user.available_amount} 元。` | `AMOUNT_AFFORDABLE` |
| 3 | `term_fit.raw_score = 1.00` | 固定期限：`产品期限为 {term_days} 天，符合您的{期限中文标签}期限偏好。`；非固定期限：`产品开放规则为“{open_rule}”，最低持有 {min_holding_days} 天，符合您的{期限中文标签}期限偏好。` | `TERM_PREFERENCE_MATCH` |
| 4 | `goal_fit.raw_score >= 0.80` | `产品投资性质为“{investment_nature}”，与您的“{investment_goal}”目标相匹配。` | `INVESTMENT_GOAL_MATCH` |
| 5 | 有数值基准且 `benchmark_fit.raw_score >= 0.80` | `产品披露的业绩比较基准为“{benchmark_display}”，仅作展示，不代表实际收益。` | `BENCHMARK_RELATIVE_HIGH` |
| 6 | `ratio <= 0.10` | 不额外增加第六条理由，只增加命中规则说明。 | `LOW_PURCHASE_BURDEN` |

所有推荐项的 `matched_rules` 还必须依序包含 `DATA_VALID`、`PRODUCT_ON_SALE`、`RISK_WITHIN_LIMIT`、`AMOUNT_AFFORDABLE` 四个硬过滤通过项，随后按上表顺序附加已触发的软规则。`LOW_PURCHASE_BURDEN` 排在 `BENCHMARK_RELATIVE_HIGH` 之后。

### 4.6 排序与可重复性

1. 第一排序键：总分降序。
2. 第二排序键：`product_code` 按字符串升序，解决同分。
3. 不加入随机扰动；相同输入、权重与时间无关字段必须得到相同产品顺序。
4. `generated_at` 可以不同，但不得影响分数和排序。
5. `rank` 是截断后的连续序号，不是全局候选中的原始位置。

---

## 5. 数据采集、风险与降级预案

### 5.1 公开采集边界

- 只访问无需登录即可查看的公开披露信息；遵守网站使用条款和访问限制。
- 遇到反爬、验证码、访问拒绝或频控时停止或降低频率，不绕过验证码、不伪造会话、不破解接口保护。
- 采集器采用低频、超时、缓存最近有效快照的设计；外部网站不可用不得阻止 FastAPI 使用本地文件启动。
- 页面结构变化导致字段无法可靠解析时，将记录判为无效并保留旧快照，不能用猜测值填充。
- 每次采集先在临时文件中完成整份校验，通过后再原子替换 `data/products.json`；失败采集不得清空或截断最近有效文件。

### 5.2 内置最小样本

内置样本是系统的一等演示数据源，必须随项目一起交付，而不是采集失败后临时生成。

| 样本 | 最低内容要求 |
|---|---|
| `products.min.json` | 至少 12 个虚构产品；覆盖 R1–R5、五种投资性质和三种期限类型；至少 10 个在售；包含不同起购金额；保证每个 C1–C5 演示用户至少有一个符合风险与金额条件的候选。 |
| `users.min.json` | 至少 5 个虚构用户，覆盖 C1–C5，并覆盖四种期限偏好和四种投资目标中的主要组合。 |

样本约束：

- 产品代码必须以 `DEMO-` 开头，`source_type=builtin`、`source_name=内置样本`、`source_url=null`、`collected_at=null`。
- 产品和机构名称必须明确为示例或虚构，不冒充真实在售产品。
- 样本仍需满足全部 schema 和交叉校验，不因为是样本就省略字段。
- 内置样本不参与“公开数据是否最新”的判断，界面必须醒目标注其来源。

### 5.3 产品加载与补足算法

服务每次启动或重新加载快照时按以下固定规则形成产品集合：

1. 读取并校验 `data/products.json`，得到有效公开产品集合 P；文件缺失或整体验证失败时 P 为空，并保留告警。
2. 读取并校验 `products.min.json`，得到内置集合 B。
3. 若 P 的数量大于等于 12，使用 P，`mode=public`。
4. 若 P 的数量为 1–11，以 P 为主，按 `product_code` 升序从 B 补足至 12 个；若 B 全部用完仍不足，则使用全部可得产品，`mode=mixed`。
5. 若 P 为空且 B 非空，使用 B，`mode=fallback`。
6. 公开和内置产品按 `product_code` 去重；公开记录优先。最终数量、`public_count`、`builtin_count` 必须与实际集合一致。
7. 若 P、B 均无有效产品，产品列表和推荐返回 50301；页面仍应显示统一声明和本地错误说明。

“补足至 12”是最低演示目标，不是把有效公开产品裁剪到 12 个：当 P 已达到 12 个时，应保留全部有效公开产品。

### 5.4 过期与部分无效数据

- `latest_collected_at` 距当前超过 168 小时仅设置 `is_stale=true` 并告警，不自动丢弃最近有效公开快照。
- 过期告警固定建议文案：`公开产品快照已超过 168 小时，结果仅用于离线演示。`
- 若整份公开文件结构无效，则整个 P 为空；若信封有效但个别产品无效，该记录不进入服务最终加载集合，只记录中文告警，不向前端输出残缺产品对象。
- 公开有效数量统计用于补足判断时，只统计通过 2.2 契约校验的记录；无效记录不得帮助达到 12 个的门槛。
- `INVALID_REQUIRED_DATA` 是引擎独立调用时的防御性过滤；服务正常路径只传入通过校验的产品，因此该排除计数通常为 0，独立引擎测试可以为非 0。

### 5.5 用户数据降级

| 场景 | 行为 |
|---|---|
| `data/users.json` 有效 | 使用运行时用户，`source=runtime`。 |
| 运行时文件缺失、损坏或 ID 重复，内置用户有效 | 使用内置用户，`source=fallback`，页面显示告警。 |
| 在内置用户状态下提交测评 | 复制当前内置用户列表到新的运行时文件后更新目标用户，内置文件保持只读。 |
| 两类用户文件都无效 | 用户列表、测评、推荐返回 50302；纯产品列表仍可继续演示。 |

### 5.6 故障矩阵

| 故障 | 系统行为 | 是否阻断演示 |
|---|---|---:|
| 公开网站反爬或网络超时 | 保留旧公开快照；无快照则使用内置样本。 | 否 |
| 公开产品少于 12 个 | 合并内置样本并返回 `mixed` 和告警。 | 否 |
| 公开快照过旧 | 继续使用，标记 `is_stale` 和告警。 | 否 |
| 采集字段缺失 | 排除无效记录，不猜值；必要时补足样本。 | 否 |
| 推荐结果为空 | HTTP 200、空列表和排除统计，前端给中性提示。 | 否 |
| 推荐权重配置损坏 | 使用默认权重并告警。 | 否 |
| 用户运行时文件损坏 | 使用内置用户；测评时创建新的运行时文件。 | 否 |
| 产品与内置样本同时不可用 | 相关接口返回 50301，前端显示错误与声明。 | 是，仅产品/推荐 |
| 用户与内置样本同时不可用 | 用户相关接口返回 50302，产品列表仍可访问。 | 部分 |
| 测评写盘失败 | 返回 50001，不展示“已保存”的假成功。 | 部分 |

---

## 6. 展示层设计与声明位置

### 6.1 单页结构

`web/index.html` 至少包含以下区域，全部数据来自 API：

1. **顶部标题与全局声明栏**：项目名、`仅供学习演示，不构成投资建议。`、当前数据模式。
2. **用户选择区**：用户列表、当前 C 等级、可投资金额、期限偏好、投资目标。
3. **风险测评区**：五题问卷、提交状态、总分和新 C 等级；明确“演示问卷”。
4. **个性化推荐区**：推荐卡片、产品风险、总分、五维分数、推荐理由、命中规则和排除统计。
5. **产品浏览区**：风险/性质/关键词筛选、分页、完整产品字段和数据来源。
6. **数据状态区**：`public/mixed/fallback` 中文说明、公开采集时间、过期与补足告警。
7. **页脚**：再次显示统一声明及“业绩比较基准不代表实际收益或收益承诺”。

### 6.2 前端展示约束

- 产品风险统一显示 `R1–R5`，用户风险统一显示 `C1–C5`，不得混用。
- 推荐卡片必须同时展示用户 C 等级和产品 R 等级，让适当性过滤可见。
- 不能只展示总分而隐藏推荐理由；默认展示理由，命中规则和分维度得分可折叠。
- 内置样本需显示“内置虚构样本”，公开数据需显示来源名称；不得统一样式伪装为实时公开数据。
- 基准为空时显示“未披露数值化业绩比较基准”，不得显示 `0%`。
- 推荐为空时展示排除统计和“调整画像可改变演示结果”，不得引导用户提高真实风险承受能力。
- API 错误时保留页面其他可用区域，不弹出含技术堆栈的提示。

### 6.3 统一声明必须出现的位置

| 位置 | 要求 |
|---|---|
| 单页顶部全局栏 | 始终可见，显示完整声明。 |
| 风险测评结果旁 | 显示完整声明，并补充“本问卷仅为演示映射”。 |
| 个性化推荐区域标题附近 | 显示完整声明，不能只依赖页脚。 |
| 每个含业绩比较基准的推荐卡片 | 就近显示“业绩比较基准不代表实际收益或收益承诺”。 |
| 单页页脚 | 重复完整声明和基准说明。 |
| 所有 API 成功与错误响应 | 顶层 `disclaimer` 固定为完整声明。 |
| 所有产品、用户 JSON 文件信封 | 顶层 `disclaimer` 固定为完整声明。 |
| 项目设计文档与后续使用说明首页 | 首屏或开头显示完整声明。 |

---

## 7. 跨模块验收标准

### 7.1 契约验收

- 所有 JSON 示例均可被标准 JSON 解析器解析，字段名、类型、可空性与本文一致。
- 产品文件、用户文件、用户列表、产品列表、测评响应、推荐响应均通过同一套结构校验。
- 前端只依赖已定义接口，不读取数据文件，不自行推断 C/R 映射。
- 采集模块在没有任何引擎、服务和前端文件的情况下，也能独立产出符合 2.2 的产品文件。
- 引擎模块直接以内存对象运行契约测试，不需要启动 FastAPI 或访问外部网站。

### 7.2 适当性与推荐回归用例

| 用例 | 预期 |
|---|---|
| C1 用户候选中含 R2 产品 | R2 必须排除，统计到 `RISK_ABOVE_USER`。 |
| C3 用户候选中含 R1/R2/R3/R4 | R1/R2/R3 可进入后续过滤，R4 必须排除。 |
| 起购金额高于可投资金额 | 必须排除，不能靠高分进入推荐。 |
| 非在售但风险和金额均符合 | 必须排除为 `NOT_ON_SALE`。 |
| 同时存在多个失败条件 | 只按固定顺序的第一个失败原因计数。 |
| 无数值化业绩比较基准 | 不被排除，`benchmark_fit=0.50`，不生成基准高分理由。 |
| C1 且目标为长期增值，候选含权益 R5 | 仍必须排除，目标矩阵不得覆盖风险规则。 |
| 同分产品 | 按 `product_code` 升序，重复运行顺序一致。 |
| 权重改为自定义合法值 | 响应中的 `weight` 和 `weighted_points` 使用实际配置。 |
| 权重总和不为 1 | 使用默认权重并返回中文告警。 |
| 无任何合格产品 | HTTP 200，`items=[]`，有完整排除统计，不返回 404。 |
| 推荐理由检查 | 所有数字、名称、等级均能在输入字段或已定义派生分中找到依据。 |

### 7.3 降级验收

1. 删除或移走公开产品文件后，系统仍能依靠内置样本展示产品并完成推荐。
2. 公开有效产品只有 3 个时，返回 `mixed`，数量关系为 `product_count = public_count + builtin_count`。
3. 采集脚本失败不得破坏最近一次有效 `products.json`。
4. 内置用户模式下提交测评后，`users.min.json` 内容不变，新的运行时文件保存更新结果。
5. 同时损坏公开文件和内置产品文件时，API 返回约定的 503 JSON，而非 HTML 异常页或进程崩溃。

### 7.4 最终完成定义

满足以下条件即视为 v1 演示项目完成：

- 本地启动一个 FastAPI 进程即可访问 API 和 `/` 单页。
- 无网络时，使用随项目提供的 JSON 样本仍可完成“选用户—看产品—提交测评—看推荐”的闭环。
- 任意推荐结果都满足 `产品 R 等级 <= 用户 C 等级`、在售和起购金额可负担三条业务不变量。
- 每个推荐项都有可追溯分数、中文理由和命中规则。
- 页面与 API 均按要求展示声明和数据降级状态。
- 不包含登录、真实交易、数据库及超出演示规模的基础设施。

---

## 8. 开发协作提示

- 数据采集方只需先实现 2.1、2.2 和 5.1；无需等待引擎。
- 用户生成方只需实现 2.1、2.3；内置样本要求见 5.2。
- 引擎方以 2.2–2.5 和第 4 章为全部规则来源；不得新增个性化字段。
- 服务方按第 3、5 章实现加载、降级、写回和 HTTP 信封；推荐计算委托给引擎。
- 前端方只按第 3、6 章消费数据；无需了解公开网页结构或评分内部实现。
- 若发现契约歧义，应先记录并统一修订设计版本，再由各方同步修改；任何单方不得自行改变字段或规则。
