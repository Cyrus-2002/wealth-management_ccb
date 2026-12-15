# 建行理财推荐系统引擎终审验收报告

> 验收日期：2026-12-15  
> 验收对象：`ccb-wealth-recommendation-architecture`  
> 契约基线：`ARCHITECTURE.md` v1.0.0  
> 统一声明：仅供学习演示，不构成投资建议。

## 一、终审结论

**结论：可交付。**

本项目已完成公开产品采集与模拟补足、模拟用户生成、独立推荐引擎、FastAPI v1 服务、单文件前端及自动化测试。数据校验、13 项自动化测试、真实进程 HTTP 验证、Chromium 页面验证及全用户合规检查均有实际执行结果支撑。

- **未发现未修复的阻断交付问题。**
- **风险适当性：0 越级。** 推荐结果始终满足产品 `R` 等级数字不高于用户 `C` 等级数字。
- **资金适当性：0 越界。** 推荐结果始终满足 `min_purchase_amount <= available_amount`。
- **可推荐性：全部推荐项均为在售产品。**
- **全部 20 个模拟用户的全量合规检查违规总数为 0。**

交付边界保持为本地学习演示：不包含真实客户信息、登录认证、数据库、真实交易、资金流转、机器学习或收益预测。公开数据与模拟数据明确区分，业绩比较基准不构成实际收益或收益承诺。

## 二、问题清单与处理结果

### 2.1 开发中发现并已修复的问题

| 编号 | 文件及函数位置 | 严重度 | 问题 | 修复与复核结果 |
|---|---|---|---|---|
| FIXED-001 | `collect_products.py:262`，`make_mock_products`；具体名称生成位于 `collect_products.py:282` | 中 | 初版以 `natures[index - 1]` 直接索引；当模拟补足数量大于 5 时会发生 `IndexError`，影响本次需要生成 17 条模拟产品的场景。 | 已改为 `natures[(index - 1) % 5]`，按五种投资性质循环生成。最终成功生成 17 条模拟产品，30 条产品完整校验通过；12 条内置最小样本也已生成。 |

**当前未修复问题：无。** 未遗留 P0/P1/P2 级功能或合规缺陷。

### 2.2 提示与冻结契约冲突的裁决

以下事项属于输入要求之间的冲突，不作为实现缺陷处理；实现统一服从冻结的 v1 契约，没有静默改名或增加重复接口。

| 编号 | 文件及函数位置 | 严重度 | 冲突与裁决 | 后续建议 |
|---|---|---|---|---|
| DEC-001 | `validate_data.py` 的产品字段集合；`collect_products.py:140` `normalize_wealthccb`、`collect_products.py:262` `make_mock_products` | 已裁决 | 后续简写提示提及 `remark`，但冻结产品 Schema 不含该字段。最终未增加 `remark`，避免破坏严格字段集合。 | 如未来确需该字段，应先升级 `schema_version` 与 API 主版本，再同步修改所有模块。 |
| DEC-002 | `app/main.py:252` `get_users`、`app/main.py:259` `get_products`、`app/main.py:296` `submit_assessment`、`app/main.py:334` `get_recommendations` | 已裁决 | 后续简写路径与冻结 `/api/v1` 路径不一致。最终只实现冻结的四个 v1 接口，没有维护双套路由。 | 调用方应使用本报告第五节约定的实际路径。 |
| DEC-003 | `engine/recommend.py:77` `recommend`，排序位于 `engine/recommend.py:84` | 已裁决 | “同分按 `benchmark_max` 优先”与冻结架构冲突。最终按总分降序、`product_code` 字符串升序，保证可重复性。 | 不应通过临时调参改变该规则；如需变更应升级契约并补充回归测试。 |
| DEC-004 | `engine/reason.py:17` `generate_reasons` | 已裁决 | “一句理由”与冻结推荐 Schema 的 2–5 条理由数组冲突。最终返回 `recommendation_reasons` 数组，每项 2–5 条中文理由。 | 前端可折叠展示，但不应把数组改为字符串。 |

## 三、数据采集与文件验收

### 3.1 公开采集实际结果

采集实现仅使用 Playwright 访问无需登录的公开页面，不使用 `requests`，不绕过验证码、访问限制或频控。

| 公开来源 | 本次实际观察 |
|---|---|
| 中国理财网“建信理财”检索 | 13 条募集产品 |
| 中国理财网“中国建设银行”检索 | 0 条符合发行机构精确条件的募集产品 |
| 建设银行官网理财频道默认区域 | 页面显示 0 只产品 |
| 建信理财官网募集列表 | 16 条原始记录 |
| 建信理财官网标准化并通过契约 | 13 条公开产品记录 |

公开页面字段不足或无法可靠映射时不猜测必填值。人工说明书 JSON 导入通道已保留，但本次没有人工说明书文本，因此按授权直接使用显式模拟数据补足。

关键实现位置：

- `collect_products.py:140` `normalize_wealthccb`：公开记录标准化，缺失必要字段时丢弃。
- `collect_products.py:200` `collect_public_products`：三个公开渠道的 Playwright 采集与异常降级。
- `collect_products.py:241` `load_manual_products`：人工说明书抽取 JSON 的逐条校验。
- `collect_products.py:262` `make_mock_products`：生成显式模拟产品。
- `collect_products.py:321` `main`：合并、补足、整份校验及原子写入。

### 3.2 产品文件

`data/products.json` 验收结果：

- 总数：**30 条**，达到不少于 30 条要求。
- 公开产品：**13 条**。
- 模拟产品：**17 条**。
- 模拟标识：产品代码以 **`MOCK-`** 开头，名称为模拟演示产品，机构为模拟理财公司，来源为 `builtin / 内置样本`，`source_url` 与 `collected_at` 均为 `null`。
- 所有产品保留冻结字段，风险、基准、期限、金额、币种、状态和来源均通过校验。

`data/fallback/products.min.json` 同时提供 12 条显式模拟最小样本，用于本地降级演示。

### 3.3 用户文件

`data/users.json` 验收结果：

- 总数：**20 条**确定性模拟用户。
- 等级分布：**C1、C2、C3、C4、C5 各 4 人**，满足每级至少 3 人。
- 生成位置：`generate_users.py:42` `generate_users`；原子写入位于 `generate_users.py:59` `write_users`。
- 不含真实姓名、证件信息或其他真实个人资料。
- `data/fallback/users.min.json` 提供内置用户降级文件。

### 3.4 校验命令实际输出

执行命令：

```bash
python validate_data.py
```

实际结果：

```text
产品文件：通过（30 条，公开 13 条，模拟 17 条）
用户文件：通过（20 条，{'C1': 4, 'C2': 4, 'C3': 4, 'C4': 4, 'C5': 4}）
全部通过。
```

## 四、推荐引擎与合规验收

### 4.1 实现核验

| 能力 | 实现位置 | 验收结论 |
|---|---|---|
| 固定顺序硬过滤 | `engine/filter.py:24` `filter_products` | 数据有效性 → 在售状态 → 风险 → 起购金额；按首个失败原因统计，评分无法使被排除产品复活。 |
| 五维确定性评分 | `engine/score.py:113` `score_products` | 风险 0.30、期限 0.25、目标 0.20、基准 0.15、起购负担 0.10；返回完整评分明细。 |
| 同风险组基准相对分 | `engine/score.py:94` `benchmark_scores` | 不跨风险等级比较；无数值基准时采用中性分，不生成基准高分理由。 |
| 中文理由及命中规则 | `engine/reason.py:17` `generate_reasons`、`engine/reason.py:67` `build_reason_data` | 每项 2–5 条理由，含四项硬过滤通过记录；金额格式化且无数值基准时不出现 `null/None`。 |
| 推荐编排入口 | `engine/recommend.py:77` `recommend` | 签名满足 `recommend(user, products, top_n=8)`；先过滤后评分，再排序、截断并连续编号。 |

### 4.2 自动化测试

执行命令：

```bash
pytest tests/test_engine.py tests/test_api.py -q
```

实际结果：**`13 passed`**。仅出现 Starlette/httpx 弃用警告，无测试失败。

其中引擎 6 项测试覆盖：

1. C2 面对 R1–R5 候选时，R3/R4/R5 越级数为 0，风险排除计数为 3。
2. 超过可投资金额的产品被排除，不能靠高分重新进入。
3. 合格产品少于 `top_n` 时全部返回且排名连续。
4. 未披露基准不产生 `null/None` 理由。
5. 多失败条件只统计固定顺序中的首个失败原因。
6. 真实产品文件上的 C2、50,000 元、短期样例返回 8 条。

服务 7 项测试覆盖：用户列表、产品分页、推荐响应严格字段、中文 404、风险测评及持久化、无效问卷 422、全部数据文件缺失时明确 503 路径错误。

### 4.3 真实样例

真实用户 **`U003`**：C2、可投资 50,000 元、短期偏好。

调用 `recommend(user, products, top_n=8)` 实际返回 **8 条**，产品风险顺序为：

```text
R2, R2, R1, R2, R1, R1, R2, R1
```

全部产品风险不高于 C2，起购金额均不超过 50,000 元，推荐理由未出现 `null` 或 `None`。

### 4.4 合规实测汇总

| 检查对象 | 返回数量 | 风险越级 | 金额越界 | 结论 |
|---|---:|---:|---:|---|
| C1 用户 `U008` | 6 | **0** | **0** | 通过 |
| C2 用户 `U003`，`top_n=20` | 20 | **0** | **0** | 通过 |
| 全部 20 个模拟用户 | 按各自合格候选返回 | **0** | **0** | **全量合规违规总数 0** |

专项测试中，C2 用户输入包含 R3、R4、R5 产品时，这三类产品全部被 `RISK_ABOVE_USER` 排除，最终越级数为 **0**。风险过滤和金额过滤没有关闭参数，推荐 API 也不接受调用方直接传入风险等级绕过当前用户画像。

## 五、FastAPI 服务验收

### 5.1 已实现接口

| 方法 | 路径 | 位置 |
|---|---|---|
| GET | `/api/v1/users` | `app/main.py:252` `get_users` |
| GET | `/api/v1/products` | `app/main.py:259` `get_products` |
| POST | `/api/v1/users/{user_id}/risk-assessment` | `app/main.py:296` `submit_assessment` |
| GET | `/api/v1/users/{user_id}/recommendations?limit=8` | `app/main.py:334` `get_recommendations` |
| GET | `/` | `app/main.py:347` `index`，托管单文件页面 |

数据加载与降级位于 `app/main.py:61` `DataStore`、`app/main.py:128` `DataStore.load`；测评原子写回位于 `app/main.py:192` `DataStore.persist_users`。

### 5.2 真实进程与 curl 结果

已实际通过 Uvicorn 启动服务，并使用 curl 验证，而非仅依赖 TestClient：

| 请求 | HTTP 状态 | 实际结果 |
|---|---:|---|
| `/api/v1/users` | 200 | 返回 20 个用户，`data.source=runtime`。 |
| `/api/v1/users/U003/recommendations?limit=8` | 200 | 返回 8 个推荐项；顶层字段严格为 `code,data,disclaimer,message`。 |

成功响应采用 `code=0`、`message=成功`、业务 `data` 和固定 `disclaimer`；失败响应保持同一字段集合且 `data=null`。验收使用的 Uvicorn 进程已在检查完成后停止，没有遗留后台服务。

## 六、单文件前端验收

交付文件为根目录 `index.html`，无需 Node.js 或前端构建。后端基址为 `http://127.0.0.1:8000/api/v1`。

关键位置：

- `index.html:182` `request`：请求超时、HTTP 错误和连接失败处理。
- `index.html:220` `renderRecommendations`：推荐卡片、风险徽章、来源标签、金额、期限、分数和理由。
- `index.html:244` `loadRecommendations`：按当前用户请求 8 条推荐。
- `index.html:258` `initialize`：加载用户并默认选择 `U003`。

Chromium 实际页面验收：

1. 默认 `U003` 显示 **8 张推荐卡片**，风险徽章与引擎样例序列一致。
2. 切换 `U002` 后显示 **6 张推荐卡片**，全部为 R1。
3. 页面脚本错误收集结果为 **`[]`**。
4. 顶部展示“本系统仅供学习演示，理财非存款、产品有风险、投资须谨慎”。
5. 模拟产品显示模拟标签；公开产品显示公开披露，不混淆来源。
6. R1–R5 风险徽章采用由绿到红的视觉层级。
7. API 文本插入页面前通过 `escapeHtml` 转义，降低注入风险。

停止后端后，以 `file://` 直接打开页面，实际显示中文错误：

```text
后端暂不可用
无法连接后端，请先运行 uvicorn app.main:app，并确认 BASE_URL 端口正确。
```

因此“选择用户出推荐”和“后端未启动显示中文错误”两条前端验收均通过。

## 七、已验证通过的能力清单

- [x] Playwright 访问三个指定公开渠道，不访问登录或付费内容。
- [x] 公开字段无法可靠取得时不猜测，支持人工说明书 JSON 逐条校验导入。
- [x] 30 条产品：13 条公开、17 条 `MOCK-` 显式模拟。
- [x] 20 条模拟用户，C1–C5 各 4 人。
- [x] 数据校验输出“全部通过”。
- [x] 独立推荐引擎不依赖 FastAPI 或外部网站即可运行。
- [x] 数据有效性、在售状态、风险、金额按固定顺序硬过滤。
- [x] C2 对 R3/R4/R5 输入的推荐越级数为 0。
- [x] 全部 20 用户风险越级、金额越界及状态违规检查总数为 0。
- [x] 真实 C2、50,000 元、短期样例返回 8 条推荐。
- [x] 五维评分、完整分数明细、2–5 条中文理由和命中规则。
- [x] 同分按 `product_code` 升序，结果可重复。
- [x] 13 项引擎与 API 自动化测试全部通过。
- [x] Uvicorn 实际启动，curl 返回冻结契约 JSON。
- [x] 风险测评计分、等级映射和隔离测试写回通过。
- [x] 数据文件全部缺失时返回带明确文件路径的中文 503 JSON。
- [x] Chromium 中选用户、切换用户和推荐渲染通过，页面脚本无错误。
- [x] 后端不可用时显示可操作的中文错误。
- [x] 声明、数据模式、公开/模拟来源和基准非收益承诺说明可见。
- [x] 未引入数据库、认证、真实交易、微服务或超范围数据层逻辑。

## 八、运行与使用说明

在项目根目录执行：

```bash
python -m pip install fastapi uvicorn playwright pytest httpx
python -m playwright install chromium
python collect_products.py
python generate_users.py
python validate_data.py
uvicorn app.main:app
```

随后访问 `http://127.0.0.1:8000/`。无需重新采集时，可直接使用随项目交付的 JSON 文件启动服务；外部网站不可用不影响本地样本演示。

> 公开网页结构和募集状态会变化，后续重新采集得到的数量可能不同。业绩比较基准仅用于同风险候选的相对评分，不代表实际收益；本系统所有结果仅供学习演示，不构成投资建议。
