# 建行理财推荐系统引擎

> **仅供学习演示，不构成投资建议。**  
> 本项目不采集真实客户信息，不提供登录、真实风险测评、交易、购买、赎回或资金流转能力。产品与用户数据用于本地演示；模拟产品以 `MOCK-` 显式标识，公开数据保留来源与采集时间，二者不会混淆。

一个本地运行的理财推荐演示系统：用 Playwright 采集公开产品信息，按冻结的 v1 契约校验产品与模拟用户，由独立的确定性规则引擎完成适当性过滤、五维评分和中文解释，再通过 FastAPI 与单文件前端展示结果。

仓库地址：<https://gitee.com/cyrus2002/wealth-management_ccb>

---

## 目录

- [项目特点](#项目特点)
- [系统结构](#系统结构)
- [快速开始](#快速开始)
- [数据准备与重新采集](#数据准备与重新采集)
- [启动服务](#启动服务)
- [API 使用说明](#api-使用说明)
- [推荐引擎规则](#推荐引擎规则)
- [前端页面](#前端页面)
- [测试与验收](#测试与验收)
- [数据与降级策略](#数据与降级策略)
- [项目目录](#项目目录)
- [配置说明](#配置说明)
- [常见问题](#常见问题)
- [设计边界与声明](#设计边界与声明)

---

## 项目特点

- **公开数据优先、显式模拟补足**：使用 Playwright 访问中国理财网、建设银行官网和建信理财官网的公开页面；公开记录不足时，使用以 `MOCK-` 开头的模拟产品补足至 30 条。没有人工说明书文本时不会假装成公开产品。
- **适当性硬过滤不可绕过**：产品必须通过数据有效、在售、风险和起购金额四道固定顺序的硬过滤，才能进入评分。目标、期限、基准仅参与软评分，不能覆盖风险或金额限制。
- **结果可解释**：每条推荐包含总分、五维分数明细、2–5 条中文理由和命中规则。理由只引用用户、产品及规则已产生的值，不生成收益承诺。
- **确定性输出**：总分相同时按 `product_code` 字符串升序排列，相同输入和权重得到稳定的产品顺序。
- **数据降级**：运行时产品不足时自动合并内置虚构样本；文件失效时回退到内置最小样本；两档均不可用时返回带明确原因的中文 503 JSON。
- **零外部基础设施**：数据是 UTF-8 JSON 文件，不需要数据库、缓存、消息队列、Node.js 或前端构建。
- **本地闭环**：一个 FastAPI 进程同时提供 API 和单文件页面，断网时也可以用随项目提供的数据完成选择用户、查看推荐、查看数据和提交演示风险测评。
- **测试覆盖核心不变量**：13 项自动化测试覆盖风险越级、金额过滤、过滤顺序、分数结构、理由空值、API 字段、风险测评和文件缺失降级。

当前交付快照的实测结果：

| 项目 | 结果 |
|---|---|
| 产品数量 | 30 条（公开 13 条、`MOCK-` 模拟 17 条） |
| 模拟用户 | 20 人，C1–C5 各 4 人 |
| 数据校验 | `python validate_data.py`：全部通过 |
| 自动化测试 | 13 passed |
| C2 真实样例 | `U003`，5 万元、短期，返回 8 条 |
| 全部 20 用户合规检查 | 风险越级 0、金额越界 0 |
| 浏览器检查 | 默认 8 张卡片，切换用户正常，页面脚本错误为 `[]` |

> 公开募集列表会随市场变化，重新采集后的公开数量可能不同；模拟补足数量会按 `--target` 调整，因此上述 13/17 是当前快照结果，不是代码常量。

---

## 系统结构

```text
公开披露页面 ──Playwright──> 采集与标准化 ──> data/products.json ──┐
                                                                    ├──> JSON 仓储 ──> 推荐引擎 ──> FastAPI ──> index.html
内置最小产品样本 ───────────────────────────────────────────────────┘                         ▲
                                                                                             │
模拟用户脚本 ──> data/users.json ────────────────────────────────────────────────────────────┤
内置最小用户样本 ──> 用户文件缺失或损坏时只读降级 ────────────────────────────────────────────┘
```

处理原则：

1. `collect_products.py` 只负责生成符合冻结契约的产品文件，不实现推荐逻辑。
2. `engine/` 是独立 Python 规则引擎，输入用户、产品和 `top_n`，输出完整推荐结果，不依赖 HTTP 或文件写入。
3. `app/main.py` 负责加载文件、降级、接口信封、测评写回和托管页面，不自建另一套推荐规则。
4. `index.html` 只通过 API 展示数据，不在浏览器重新计算适当性或评分。
5. `ARCHITECTURE.md` 是冻结的 v1.0.0 数据与接口契约；变更字段或规则前应先升级契约版本。

技术栈：

- Python 3.10+
- FastAPI、Uvicorn
- Playwright（Chromium）
- 原生 HTML、CSS、JavaScript，单文件页面
- pytest、httpx（测试）

---

## 快速开始

环境要求：Python 3.10 或更高版本。推荐在虚拟环境中安装依赖。

### 1. 安装依赖

Linux / macOS：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
```

Windows PowerShell：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
```

如果系统缺少 Chromium 运行所需的系统库，可使用：

```bash
python -m playwright install --with-deps chromium
```

采集器默认优先使用 `/usr/bin/chromium`（存在时），否则使用 Playwright 管理的 Chromium。也可以显式指定可执行文件：

```bash
CHROMIUM_PATH=/path/to/chromium python collect_products.py
```

### 2. 检查随项目提供的数据

仓库已包含可直接演示的数据，无需先访问外部网站：

```bash
python validate_data.py
```

预期输出与本次交付快照一致：

```text
产品文件：通过（30 条，公开 13 条，模拟 17 条）
用户文件：通过（20 条，{'C1': 4, 'C2': 4, 'C3': 4, 'C4': 4, 'C5': 4}）
全部通过。
```

### 3. 启动服务

在项目根目录执行：

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

然后访问：

- 演示页面：<http://127.0.0.1:8000/>
- API 文档：<http://127.0.0.1:8000/docs>

前端中的 `BASE_URL` 默认是 `http://127.0.0.1:8000/api/v1`。如果修改了后端主机、端口或使用其他机器访问，应同步修改 `index.html` 顶部的 `BASE_URL`，或通过反向代理保持该路径一致。

开发时可使用热重载：

```bash
uvicorn app.main:app --reload
```

### 4. 运行测试

```bash
python -m pytest tests/test_engine.py tests/test_api.py -q
```

预期为 `13 passed`。API 测试会把 `data/` 复制到 pytest 临时目录，并在临时目录测试风险测评写回，不会修改仓库中的模拟用户文件。

---

## 数据准备与重新采集

### 公开采集

```bash
python collect_products.py --target 30
```

数据流：

1. 使用一个无头 Chromium 浏览器依次访问三个公开来源：
   - 中国理财网：`https://www.chinawealth.com.cn/lcweb/management/proScreen`
   - 建设银行官网理财频道：`https://finance.ccb.com/chn/finance/products/self/product_list.shtml`
   - 建信理财官网：`https://www.wealthccb.com/#/product`
2. 中国理财网按“建信理财”“中国建设银行”检索募集产品，并按发行机构名称精确筛选用于核对。
3. 建信理财官网选择“募集”状态，逐页读取浏览器已经接收的列表响应。
4. `normalize_wealthccb` 只对能够可靠取得的字段进行标准化。缺少代码、风险等级、起购金额、投资性质或无法确定期限规则时，该记录被丢弃，不进行猜测。
5. 公开记录与人工抽取记录合并、按产品代码去重后，如果不足 `--target` 条，则使用 `make_mock_products` 生成显式模拟产品补足。
6. 完整文件先通过 `validate_document` 整份校验，再使用临时文件加 `os.replace` 原子替换 `data/products.json`。

采集器遵守低频访问原则，页面之间有随机延时，访问失败时进行有限重试，不绕过登录、验证码、访问拒绝或频控。公开渠道不可用或页面结构变化时，不影响使用仓库已经提供的快照或内置样本启动服务。

### 人工说明书 JSON 导入

如果已有产品说明书的逐条人工抽取结果，可以将其放入目录后导入：

```bash
mkdir -p data/manual
# 将抽取后的 JSON 放入 data/manual/
python collect_products.py --manual-dir data/manual --target 30
```

目录中的每个 `.json` 文件可以是：

- 一个完整的单产品对象；或
- 一个包含 `items` 数组的文档。

每条记录都会经过 `validate_product`。未通过冻结契约的记录会打印中文原因并被跳过，不会被自动改写成“公开数据”。

### 重新生成模拟用户

```bash
python generate_users.py
```

该命令会以原子写入方式覆盖 `data/users.json`，生成 20 个确定性模拟用户，并将风险测评相关字段重置为 `null`。

> 重新运行采集或用户生成前，如已有需要保留的测评结果或人工修改，请先备份 `data/products.json`、`data/users.json` 以及 `data/fallback/` 中的样本。

### 内置降级样本

- `data/fallback/products.min.json`：12 条虚构产品，代码以 `MOCK-` 开头，覆盖 R1–R5、五种投资性质和不同起购金额。
- `data/fallback/users.min.json`：20 条虚构用户，与运行时用户文件结构一致。

采集脚本在写入主产品文件时会同步重建 12 条内置最小产品样本；内置样本始终使用 `source_type=builtin`、`source_name=内置样本`，不会冒充公开数据。

---

## API 使用说明

基础前缀为 `/api/v1`。所有接口返回统一的四字段信封：

```json
{
  "code": 0,
  "message": "成功",
  "data": {},
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

失败响应保持同一字段集合，`data=null`，`message` 为中文可读原因。接口不返回服务器路径、堆栈或内部异常文本。

### 接口总览

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/v1/users` | 获取全部模拟用户，按 `user_id` 升序 |
| GET | `/api/v1/products` | 查询合并降级后的产品列表，支持筛选和分页 |
| POST | `/api/v1/users/{user_id}/risk-assessment` | 提交演示问卷并写回 C1–C5 |
| GET | `/api/v1/users/{user_id}/recommendations` | 获取个性化推荐 |
| GET | `/` | 托管单文件前端页面 |

### 获取用户列表

```bash
curl http://127.0.0.1:8000/api/v1/users
```

响应 `data` 结构：

```json
{
  "source": "runtime",
  "total": 20,
  "items": [
    {
      "user_id": "U003",
      "display_name": "演示用户003",
      "risk_level": "C2",
      "available_amount": 50000,
      "term_preference": "short",
      "investment_goal": "稳健增值",
      "assessment_score": null,
      "assessed_at": null
    }
  ]
}
```

`source=runtime` 表示成功读取运行时用户文件；`source=fallback` 表示正在只读使用内置用户样本。

### 查询产品

```bash
curl 'http://127.0.0.1:8000/api/v1/products?page=1&page_size=20'
curl 'http://127.0.0.1:8000/api/v1/products?risk_level=R2&investment_nature=固收'
curl 'http://127.0.0.1:8000/api/v1/products?keyword=建信&page=1&page_size=10'
```

查询参数：

| 参数 | 默认值 | 规则 |
|---|---|---|
| `risk_level` | 无 | 精确匹配 `R1`–`R5`；只是产品筛选，不代表用户适当性 |
| `investment_nature` | 无 | 精确匹配 `现金管理`、`固收`、`固收+`、`混合`、`权益` |
| `keyword` | 空 | 去除首尾空白后，对产品名称、代码和发行机构做不区分英文大小写的包含匹配 |
| `page` | 1 | 大于等于 1；超过末页返回空 `items` |
| `page_size` | 20 | 1–100 |

多个条件按 AND 组合，结果按 `product_code` 升序。`data.total` 是筛选后的数量，`data.data_meta.product_count` 是筛选前实际加载的总数量。

### 提交演示风险测评

```bash
curl -X POST 'http://127.0.0.1:8000/api/v1/users/U003/risk-assessment' \
  -H 'Content-Type: application/json' \
  -d '{
    "answers": [
      {"question_id": "q1", "option_id": "C"},
      {"question_id": "q2", "option_id": "B"},
      {"question_id": "q3", "option_id": "C"},
      {"question_id": "q4", "option_id": "B"},
      {"question_id": "q5", "option_id": "B"}
    ]
  }'
```

规则：

- 必须恰好包含 `q1`–`q5` 各一次，选项只能是大写 `A`、`B`、`C`、`D`。
- `A=1`、`B=2`、`C=3`、`D=4`，总分 5–20。
- 5–7 分对应 `C1`，8–10 分对应 `C2`，11–13 分对应 `C3`，14–16 分对应 `C4`，17–20 分对应 `C5`。
- 只修改目标用户的 `risk_level`、`assessment_score`、`assessed_at`，其他用户画像字段保持不变。
- 成功后原子写回 `data/users.json`；写盘失败时恢复内存中的原值并返回 50001，不会装作保存成功。
- 该问卷只是演示映射规则，不是金融机构认可的正式风险评估。

### 获取个性化推荐

```bash
curl 'http://127.0.0.1:8000/api/v1/users/U003/recommendations?limit=8'
```

`limit` 默认为 5，范围 1–20，只限制返回条数，不改变合格候选总数。响应 `data` 的主要字段：

```json
{
  "user_id": "U003",
  "risk_level": "C2",
  "generated_at": "2026-12-15T10:00:00+08:00",
  "limit": 8,
  "candidate_count": 30,
  "eligible_count": 10,
  "excluded_summary": [
    {"rule_id": "INVALID_REQUIRED_DATA", "count": 0},
    {"rule_id": "NOT_ON_SALE", "count": 0},
    {"rule_id": "RISK_ABOVE_USER", "count": 18},
    {"rule_id": "INSUFFICIENT_AMOUNT", "count": 2}
  ],
  "items": [
    {
      "rank": 1,
      "product": {},
      "score": 88.0,
      "score_breakdown": {
        "risk_fit": {"raw_score": 0.9, "weight": 0.3, "weighted_points": 27.0},
        "term_fit": {"raw_score": 1.0, "weight": 0.25, "weighted_points": 25.0},
        "goal_fit": {"raw_score": 1.0, "weight": 0.2, "weighted_points": 20.0},
        "benchmark_fit": {"raw_score": 0.4, "weight": 0.15, "weighted_points": 6.0},
        "purchase_fit": {"raw_score": 1.0, "weight": 0.1, "weighted_points": 10.0}
      },
      "recommendation_reasons": [
        "产品风险等级 R2，不高于您的风险测评等级 C2，符合适当性要求。",
        "起购金额为 1,000 元，不超过您的可投资金额 50,000 元。"
      ],
      "matched_rules": []
    }
  ],
  "result_message": "已按适当性规则筛选，返回 8 项推荐。",
  "data_meta": {}
}
```

说明：上面的数字是用于展示字段结构的示例，实际结果以当前数据计算为准。

必须始终满足：

```text
candidate_count = eligible_count + 四个 excluded_summary.count 之和
```

没有合格产品不是接口错误：仍返回 HTTP 200、`items=[]`、`eligible_count=0` 和完整排除统计。

### 错误码

| HTTP | `code` | 场景 |
|---:|---:|---|
| 400 | 40001 | 查询参数格式、枚举、分页或 `limit` 不合法 |
| 404 | 40401 | 用户不存在 |
| 422 | 42201 | 问卷缺题、重题、未知题目或选项、请求体结构错误 |
| 500 | 50001 | 用户测评结果无法持久化 |
| 503 | 50301 | 公开与内置产品均无法形成有效产品集合 |
| 503 | 50302 | 运行时与内置用户均不可用，且请求依赖用户数据 |

例如：

```json
{
  "code": 40401,
  "message": "用户不存在：U999",
  "data": null,
  "disclaimer": "仅供学习演示，不构成投资建议。"
}
```

---

## 推荐引擎规则

推荐入口：

```python
from engine.recommend import recommend

result = recommend(user, products, top_n=8)
```

`recommend` 只接收内存对象，不读写文件、不处理 HTTP。`user`、`products` 必须满足冻结的数据契约。

### 固定硬过滤顺序

过滤顺序决定排除统计，不能调整：

| 顺序 | 通过规则 | 通过条件 | 首次失败时统计为 |
|---:|---|---|---|
| 1 | `DATA_VALID` | 产品通过完整字段及交叉校验 | `INVALID_REQUIRED_DATA` |
| 2 | `PRODUCT_ON_SALE` | `sale_status == "on_sale"` | `NOT_ON_SALE` |
| 3 | `RISK_WITHIN_LIMIT` | 产品 R 数字 ≤ 用户 C 数字 | `RISK_ABOVE_USER` |
| 4 | `AMOUNT_AFFORDABLE` | `min_purchase_amount <= available_amount` | `INSUFFICIENT_AMOUNT` |

只有通过全部硬过滤的产品才能评分。期限偏好、投资目标、业绩比较基准和起购金额占比只能影响分数，不能使被排除的产品重新进入结果。

### 五维评分

总分公式：

```text
总分 = 100 × Σ(维度原始分 × 有效权重)
```

| 维度 | 默认权重 | 衡量内容 |
|---|---:|---|
| `risk_fit` | 0.30 | 在风险不越级前提下，产品风险与用户 C 等级的距离 |
| `term_fit` | 0.25 | 最短资金占用天数与用户期限偏好的匹配 |
| `goal_fit` | 0.20 | 投资性质与流动性、稳健、均衡、长期目标的启发式匹配 |
| `benchmark_fit` | 0.15 | 同一产品风险等级内，数值化业绩比较基准中点的相对位置 |
| `purchase_fit` | 0.10 | 最低起购金额占可投资金额的比例 |

补充规则：

- 权重从 `config/recommendation.json` 读取；缺失、字段不对、非有限值或总和不为 1 时回退默认值，并给出中文告警。
- 基准只在同一风险等级组内比较，不跨 R1–R5 比较。
- `benchmark_type` 为 `none` 或 `other` 时，基准分固定为中性值，不参与组内最高最低值计算。
- 最终按总分降序排列，同分按 `product_code` 字符串升序排列，不加入随机扰动。

### 推荐理由与命中规则

每个推荐项包含：

- 2–5 条中文 `recommendation_reasons`，顺序固定为风险、金额、期限、目标、基准。
- 风险与金额理由始终出现；期限、目标、基准理由仅在对应条件满足时出现。
- 四项硬过滤通过记录，以及按固定顺序追加的软命中规则。
- 不使用“保本”“稳赚”“无风险”“保证收益”“最适合您”等承诺或绝对化措辞。
- 金额采用千分位；无基准的产品不会出现 `null` 或 `None` 理由。

---

## 前端页面

前端为根目录下的单文件 `index.html`，不需要 npm 或构建步骤，通过 FastAPI 的 `GET /` 直接访问。

页面能力：

- 顶部固定展示“本系统仅供学习演示，理财非存款、产品有风险、投资须谨慎”。
- 列出模拟用户，展示当前风险等级、可投资金额、期限偏好与投资目标。
- 默认选择 `U003` 并加载 8 条推荐；可切换用户重新加载。
- 每张卡片展示产品名称、代码、发行机构、风险徽章、投资性质、披露/模拟标签、业绩比较基准、期限规则、起购金额、总分和推荐理由。
- 风险徽章按 R1 到 R5 由绿到红区分。
- 展示数据模式（公开 / 混合 / 降级）、产品数量及告警。
- 内置“风险测评”页签，可回答五题并提交到当前选中的模拟用户。
- 请求超时为 12 秒；后端未启动、超时或业务失败时展示中文错误，不显示技术堆栈。
- API 返回的字符串在插入页面前通过 `escapeHtml` 转义。
- 浏览器不自行实现风险过滤或推荐评分规则。

校验方式：

```bash
# 启动后端后
curl -sS http://127.0.0.1:8000/ -o /tmp/index-check.html
```

或直接在浏览器打开 <http://127.0.0.1:8000/>。如果后端未启动，页面会显示：

```text
后端暂不可用
无法连接后端，请先运行 uvicorn app.main:app，并确认 BASE_URL 端口正确。
```

---

## 测试与验收

### 运行全部测试

```bash
python -m pytest tests/test_engine.py tests/test_api.py -q
```

测试范围：

- `tests/test_engine.py`（6 项）
  - C2 面对 R3/R4/R5 候选时越级数为 0
  - 超过可投资金额的产品被过滤
  - 合格产品少于 `top_n` 时全部返回且排名连续
  - 未披露基准不产生 `null/None` 理由
  - 多失败条件只统计首个失败原因
  - 真实 `data/products.json` 上 C2、5 万元、短期样例返回 8 条
- `tests/test_api.py`（7 项）
  - 用户列表、产品分页、推荐响应严格字段
  - 未知用户的中文 404
  - 风险测评计分与写回
  - 无效问卷 422 信封
  - 两档数据文件全部缺失时的 50301/50302 路径错误

### 数据校验

```bash
python validate_data.py
```

除字段集合外，校验还检查枚举、数值范围、基准上下限、固定期限与持有天数的一致性、公开/内置来源约束、`MOCK-` 明确模拟标识、产品代码唯一性和 C1–C5 用户覆盖。

### 推荐合规自查

可以独立于 FastAPI 直接调用引擎：

```python
import json
from pathlib import Path
from engine.recommend import recommend

root = Path(".")
products = json.loads((root / "data/products.json").read_text(encoding="utf-8"))["items"]
users = json.loads((root / "data/users.json").read_text(encoding="utf-8"))["items"]

total_violations = 0
for user in users:
    result = recommend(user, products, top_n=20)
    for item in result["items"]:
        r = int(item["product"]["risk_level"][1])
        c = int(user["risk_level"][1])
        if r > c or item["product"]["min_purchase_amount"] > user["available_amount"] or item["product"]["sale_status"] != "on_sale":
            total_violations += 1

print("20 用户全量合规违规总数", total_violations)
```

### 实际验收证据

仓库中的 `ACCEPTANCE_REPORT.md` 记录了本次交付的完整验收结论、问题清单和实际输出，包括：

- 数据校验“全部通过”
- `13 passed`
- Uvicorn 实际启动后的 curl 结果
- Chromium 页面实际渲染与无脚本错误结果
- C1、C2 专项和全部 20 用户的 0 越级、0 金额越界结果
- 开发中发现的模拟名称索引越界问题及已修复状态
- 提示词与冻结契约冲突时的裁决记录

---

## 数据与降级策略

### 数据文件

| 文件 | 作用 |
|---|---|
| `data/products.json` | 当前产品快照，包含公开产品和补足的模拟产品 |
| `data/users.json` | 当前 20 个模拟用户及测评结果 |
| `data/fallback/products.min.json` | 12 条内置虚构产品，用于运行时产品不足或损坏时降级 |
| `data/fallback/users.min.json` | 内置用户，用于运行时用户文件缺失或损坏时降级 |

所有文件使用统一信封：

```json
{
  "schema_version": "1.0.0",
  "generated_at": "2026-12-15T10:00:00+08:00",
  "disclaimer": "仅供学习演示，不构成投资建议。",
  "items": []
}
```

### 产品合并规则

服务加载时按以下规则形成最终产品集合：

1. 运行时产品有效且不少于 12 条时，直接使用。
2. 运行时产品为 1–11 条时，按 `product_code` 升序从内置样本补足到 12 条，并产生告警。
3. 运行时产品不可用时，使用内置样本，`mode=fallback`。
4. 同时包含公开和内置时 `mode=mixed`；全部公开时为 `public`；仅内置时为 `fallback`。
5. `data_meta.product_count = public_count + builtin_count`，并记录最新公开采集时间和是否过期。
6. 两档产品都不可用时，产品与推荐接口返回 50301。

### 用户降级与写回

- 运行时用户文件有效时使用 `source=runtime`。
- 运行时文件缺失、损坏或整体校验失败时，只读使用内置用户并返回 `source=fallback`。
- 在降级状态提交风险测评时，先基于当前内置用户创建运行时用户文件，再写回本次修改；不会修改 `users.min.json`。
- 两档用户都不可用时，依赖用户的接口返回 50302；纯产品列表仍可访问。
- 每次测评写回都会产生新的 `data/users.json`；提交测评后如需恢复初始模拟用户，可运行 `python generate_users.py`。

### 公开快照说明

- 公开记录的 `source_url` 必须为 HTTP/HTTPS 地址，`collected_at` 必须为带时区时间。
- 内置样本的 `source_url` 与 `collected_at` 固定为 `null`。
- 快照超过 168 小时只产生告警，不自动丢弃旧快照。
- 外部页面结构变化导致无法可靠解析时，记录会被排除，不会猜测风险等级、起购金额或投资性质。

---

## 项目目录

```text
ccb-wealth-recommendation-architecture/
├── app/
│   ├── __init__.py
│   └── main.py                 # FastAPI 路由、文件加载/降级、测评写回、页面托管
├── config/
│   └── recommendation.json     # 五维权重与快照过期阈值
├── data/
│   ├── products.json           # 运行时产品快照（公开 + 模拟补足）
│   ├── users.json              # 20 个模拟用户
│   └── fallback/
│       ├── products.min.json   # 12 条内置虚构产品
│       └── users.min.json      # 内置用户样本
├── engine/
│   ├── __init__.py
│   ├── filter.py               # 四道硬过滤和首个失败原因统计
│   ├── score.py                # 五维评分、基准相对分、权重校验
│   ├── reason.py               # 中文推荐理由与命中规则
│   └── recommend.py            # 推荐编排入口 recommend(user, products, top_n=8)
├── tests/
│   ├── test_engine.py          # 引擎合规与边界测试
│   └── test_api.py             # API 字段、404/422/503 和写回测试
├── collect_products.py         # Playwright 公开采集、人工导入、模拟补足、写前校验
├── generate_users.py           # 生成 20 个确定性模拟用户
├── validate_data.py            # 冻结 v1 数据契约校验
├── index.html                  # 单文件前端（HTML + CSS + JS）
├── ARCHITECTURE.md             # 冻结架构与契约设计 v1.0.0
├── ACCEPTANCE_REPORT.md        # 终审验收报告与实测证据
├── requirements.txt            # Python 依赖
├── .gitignore                  # 缓存、虚拟环境、编辑器文件忽略规则
└── README.md                   # 本说明
```

---

## 配置说明

`config/recommendation.json`：

```json
{
  "weights": {
    "risk_fit": 0.3,
    "term_fit": 0.25,
    "goal_fit": 0.2,
    "benchmark_fit": 0.15,
    "purchase_fit": 0.1
  },
  "stale_hours": 168
}
```

约束：

- 五项权重都必须是 0–1 的有限数值，总和为 1（允许 `0.000001` 浮点误差）。
- 配置只允许调整权重和快照过期阈值，不提供关闭风险、在售状态或金额硬过滤的选项。
- 权重非法时使用默认权重并写入中文告警。
- 修改权重后重启服务生效；建议保留 `risk_fit` 不低于 0.25，`benchmark_fit` 不高于 0.20，避免弱化适当性或诱导“唯收益”。

---

## 常见问题

### 页面提示“后端暂不可用”

1. 确认已在项目根目录运行 `uvicorn app.main:app`。
2. 确认端口与 `index.html` 中 `BASE_URL` 一致。
3. 如果从另一台设备访问，把 `BASE_URL` 改为可访问主机地址，并让 Uvicorn 监听对应网卡。
4. 浏览器控制台若提示 CORS，请通过 `GET /` 访问页面；服务已允许 GET/POST 跨域请求。

### 采集器启动失败或浏览器缺失

```bash
python -m playwright install chromium
```

Linux 上缺少系统库时使用：

```bash
python -m playwright install --with-deps chromium
```

也可以安装系统 Chromium 并通过 `CHROMIUM_PATH` 指定路径。

### 采集结果只有模拟产品

可能是公开站点当前返回空结果、页面结构变化、网络失败或字段不足。查看终端打印的三个渠道访问信息；公开数据不足时系统会如实使用 `MOCK-` 模拟产品，不会伪造公开链接。

### `products.json` 或 `users.json` 校验失败

运行：

```bash
python validate_data.py
```

按输出定位具体文件和字段。运行时文件校验失败时，服务会自动尝试内置样本；如需重新生成初始模拟用户，可执行 `python generate_users.py`，但这会重置测评结果和 `assessed_at`。

### 风险测评提交后结果变了

这是预期行为：接口只更新当前用户的 `risk_level`、`assessment_score`、`assessed_at`，并原子写回 `data/users.json`。后续推荐使用最新等级。恢复初始状态请重新运行用户生成脚本。

### API 返回 50301 或 50302

- `50301`：`data/products.json` 与 `data/fallback/products.min.json` 均无法形成有效集合。
- `50302`：`data/users.json` 与 `data/fallback/users.min.json` 均不可用。

错误消息会指出相关文件路径；检查文件是否存在、JSON 是否为合法 UTF-8、字段是否满足冻结契约。

---

## 设计边界与声明

本项目严格遵守以下边界：

- 仅供个人学习、演示和代码审阅，不构成投资建议、收益预测或产品推荐。
- 产品数据来自无需登录的公开披露页面或明确标注的模拟样本；不访问付费源、真实客户资料或登录后内容。
- 不包含真实身份认证、注册、数据库、缓存、消息队列、微服务、真实风险测评或交易资金逻辑。
- 推荐结果是固定规则与启发式矩阵的演示，不预测实际收益，不承诺本金安全。
- 产品风险等级 `R1–R5` 来自公开披露或人工设定的样本，不由投资性质反推；用户等级 `C1–C5` 由模拟画像或演示问卷给出。
- 任何推荐都必须同时满足：产品风险不高于用户等级、当前在售、起购金额不超过用户可投资金额。
- 风险硬过滤先于所有软评分；业绩比较基准只在同风险组内做相对展示和打分，不代表实际收益。
- 模拟数据与公开数据通过 `source_type`、`source_name`、产品代码前缀和页面标签显式区分。
- 提交代码前请确认没有把认证信息、令牌、真实客户数据或其他敏感内容加入仓库。

更完整的字段、接口、评分公式、错误码、降级矩阵和验收标准见 [`ARCHITECTURE.md`](ARCHITECTURE.md)。本次交付的实测记录见 [`ACCEPTANCE_REPORT.md`](ACCEPTANCE_REPORT.md)。

---

**再次声明：本系统仅供学习演示，不构成投资建议。理财非存款，产品有风险，投资须谨慎。**
