# 十一关课程实施计划

> **For agentic workers:** 实施时按任务逐项执行与验证；可使用 superpowers:executing-plans。本文是待实施计划，复选框不代表已完工。

**Goal：** 保留前四关及历史成绩，按 [课程设计与学生验收样例](../specs/2026-12-01-eleven-lessons-design.md) 逐关交付 05–11，每一关都能单独进入、失败、修正、提交、续做和导出。

**Architecture：** 沿用 Next.js 同源代理、FastAPI 单执行槽、AgentScope 工具网关、SQLite 与独立实验工作区。新增能力由版本化课件声明，课程专用服务记录事实；前端只传操作意图，不给自己打分。用一个贯穿前后端的 05 试点验证接口，再逐个增加能力。

**Tech stack／依据：** Python 3.11/3.12、AgentScope 2.0.10、TypeScript、Node 22、Playwright；以 lockfile 和[契约说明](../../../contracts/README.md)为准。核对基线：main `a519a02`，契约 0.1.0（41 HTTP 操作、116 schema、11 类 SSE）。这里只记录起点，不能拿旧测试数字作为新关验收结果。

## 通用约束与审查重点

- 已发布课件不可变；第一关 1.3.0、其余三关 1.1.0 和更早版本继续按原规则运行。新增课程 ID、顺序及版本见设计表。新增 manifest 放入课程目录即会被导入；未完成的样例放测试 fixture，不发布空壳关。
- 正式与演示不可混计；内部令牌只走同源代理，模型 Key 只在后端内存。新增工具和写动作实行课程、实验、材料与权限白名单。拒绝、取消、过期、重置后不应写入。不得让模型提供的路径、主机、命令直接驱动系统操作。
- 区分教学生使用的模拟副作用与真实服务商调用。已发生或结果不明的付费调用一律不自动重发；每个新端点遵守现有归属、并发、版本冲突、幂等、脱敏规范。每关 Tips 都有“读取不调用、明确同意才生成、失败可解释、历史不新增调用”的验收。
- 五个最易漏的反例及归属：旧版本被重算（A）；两个标签覆盖草稿／证据串实验（B）；删除偏好后仍注入（C）；收到成功写入但回执丢失又投递（G）；应用重启后页面显示旧缓存冒充产物（H）。每项必须有失败样例。
- 进入前端改动前按 [apps/web/AGENTS.md](../../../apps/web/AGENTS.md) 读取本地安装版本的 Next.js 指南。以下文件名或类型标为“新增”的是拟定接口，不是已存在能力。

## 接口和数据决策（在 B 做最小实现，随关卡增加分支）

| 边界 | 复用／增量 | 验收条件 |
|---|---|---|
| 课程目录 | 修改 `contracts/lesson.schema.json` 的 order 上限 4→11，同步 `contracts/openapi.json` 摘要／详情。逐关扩展 allowed_tools、工具输入结果、规则、表单的受限集合与大小；不要放开为任意字符串。私有 rules、参考事实不进公开 Lesson。 | 新课可导入；非法序号 12、未注册 evaluator 或工具被拒绝；旧包在既有 DB 再导入一致。 |
| 观察与操作 | 新增 `GET /attempts/{attempt_id}/activity` → `{kind, revision, state, evidence_refs}`；`POST /attempts/{attempt_id}/activity/actions` 输入 `{expected_revision, action}` + Idempotency-Key，返回同一视图。路径相对 /api/v1。kind 和 action 采用按关卡区分的封闭联合；state 只给界面可见值，evidence_refs 为本实验的不透明引用。 | 同键同体回放首次成功结果；不同体 409；并发旧 revision 409；别的实验的证据不可用。不复用 Attempt.revision 作活动计数。服务端事件和工具回执才是证据。 |
| 学生输入 | 新增公开 answer_form.kind 和 answers.kind 为 `activity_review`，答案为 `{kind, activity_revision, explanation}`，服务端由当前实验和版本定位完整证据链；不接受客户端通过状态、运行轨迹或文件哈希。扩展现有 reflection-draft 联合以保存这条说明，费用同意不入草稿。 | 状态变更后提交过时版本须重新核对；刷新恢复说明和操作进度。冻结目标版本、材料版本、文件及引用；提交后再编辑不影响历史。 |
| 工具、记录 | 在 `runs.py` 中从工具注册表取 schema/描述/授权要求，由 `tools.py` 校验冻结白名单再调用具体关卡服务；后端内部动作携带 run_id、call_id。普通运行沿用 SSE；未源自 Run 的时钟、部署状态用 activity 视图读取，不伪造模型事件。 | 重连、分页、复开不会制造“再次执行”。有多轮的证据按阶段关联。Tips 只看生成时已存在的可公开记录；提交与导出只用冻结证据或带时间的已保存记录。 |
| 评分 | `grading.py` 先按关卡 evaluator 检查 facts；`model_assessment.py` 新增 rubric 提示版本与对应的一条判断标准；`submissions.py` 把当时的活动视图、证据及说明纳入冻结流程。避免把 rules、隐藏答案、连接凭据发送给教学 Agent 或 Tips。 | 客观失败不调用评分模型；正式客观全过且模型逐项通过才录为正式完成；模型错误冻结为未完成；同一提交不能因刷新再扣费。 |

新增状态建议保存在现有 Store：按 owner、attempt、课程版本分隔，活动与证据变更在 `db.py` 提供的事务内写入。调度发生项及收件箱需持久唯一约束，在 G 单独走 Alembic 迁移，不改初始迁移。课件下必须有 `manifest.json`、`intro.md`、`task.md`、`materials/`。各关目录采用设计表中的稳定 ID。每次扩展 HTTP／SSE 时同步对应 schema、examples、contracts/README、生成类型、消费端和冻结快照的读写；有破坏性的字段变化另发版本，不借扩关修改既有字段含义。

## 按依赖交付

每个任务先把本节的失败条件写为测试，单跑确认失败，再实现、跑到通过，最后连同文档一并提交。每一关前端包含导读、必做区、可选变式、恢复和提交反馈。每批 PR 可独立验收；A 不开放任何新关，B–H 只开放该批跑通的关卡。

### A · 解开四关限制，同时保护既有学生

2026-12-01 已实现并验证。用上一版代码生成测试数据库，再由本分支打开，原四关目录、旧实验和冻结提交一致。

- [ ] 先在 `apps/api/tests/test_lessons.py`、`contracts/validate.mjs` 和 `tests/e2e/learning.spec.ts` 覆盖含第 5 关的测试目录；同一课程两版本计一次，演示不计正式分子，只有四个已发布课件时仍显示四关。确认序号上限和首页分母对应测试先失败。
- [ ] 调整上表两份 schema 与 `apps/web/src/app/page.tsx`、`apps/web/src/app/help/page.tsx`，用已发布且去重的目录计算分母；保留第一关入口，清查实训页硬编码。旧复盘组件“/ 4 步”是真实步骤，不能全局替换。更新目录文字及 `.github/workflows/frontend.yml` 的 paths，覆盖仅改 content/lessons 的 PR。
- [ ] 用含旧课件、旧 Attempt 和 Submission 的数据库副本启动，验证四关内容和成绩不变；按版本查看旧提交，运行既有四关 Tips 和复盘回归。过关产物是兼容目录，不是“十一关已上线”。

### B · 05 Planning：先交付一关完整样板

2026-12-01 已实现第五关试点。已验证无 Key 演示、续做、冻结提交、正式评阅、本地 Tips 和 ZIP 活动记录。DeepSeek 另进行了计划与验收抽样。选做以导读中的依赖顺序题提供，真人独立试用仍待反馈。[实测记录](../../planning-pilot-2026-12-01.md)

- [ ] 新增 `content/lessons/05-planning/`，材料为小组时间表、教室清单及分阶段发布的变更。新增 `apps/api/src/agent_school/activities/planning.py`；共用接线在同包 `__init__.py`、`service.py`（现有 agent_school/service.py）、`main.py`、`lessons.py`、`runs.py`、`tools.py`、`grading.py`。新增 `apps/web/src/components/activity-review.tsx` 与计划视图，接实训页、草稿、提交及记录导出。检查 `contracts.py` 的运行时 DTO，不只改 JSON。
- [ ] 在活动接口实现学生动作 `advance_plan`（执行下一可行步骤）、`reveal_room_change`（只能在查时段完成且预约尚未完成时揭示）；工具 `propose_plan` 记录模型给出的步骤 ID、依赖、目标与版本。查时段、预约、通知均为教学预演，不写真实日历。拒绝循环／未知依赖；按依赖检查可行性，不比较唯一的文本或排序。
- [ ] 验收器 `plan_revised` 对照两版、变更和预演日志。新建 `apps/api/tests/test_activity_planning.py` 和 `tests/e2e/planning.spec.ts`：正确改教室通过；预约前通知、照旧地点通知、复做已完成步骤不能过；另一个实验的 plan ID 不能引用。另测刷新、双标签冲突、草稿恢复、费用未勾、评分超时、Tips 和 ZIP 冻结快照。以这关验证上表共用边界。
- [ ] 率先让两位初学者从导读走到“教室变更”并提交；若需要开发者告诉他们内部步骤 ID，修改界面或材料后重试，再做 C。

### C · 06 Memory：证明是记住偏好，而非重播聊天

- [ ] 新增 `content/lessons/06-memory/`、`activities/memory.py`、偏好视图。记忆作用域固定为本实验，工具 `remember_preference` 仅接受结构化长期键值，并须逐次批准；临时格式不允许写入长期表。学生动作 `start_session`、`forget_preference`；删除需明确点击。新会话不携带旧消息，运行冻结本次可见偏好以及读取来源。
- [ ] `memory_lifecycle` 核对保存→新会话使用→删除→再开不注入。新增 `test_activity_memory.py`：拒绝保存不写入、两个实验不共享、删除后新运行看不到、旧冻结提交不变。用故意乱序的三项待办检查后续确实排序；断言未写入临时排版偏好。浏览器覆盖关闭重开与删除确认。

### D · 07 API / MCP：接入真实的本地练习服务

- [ ] 新增 `content/lessons/07-connectors/`、`activities/connectors.py` 和受项目管理的 `practice_services/calendar/`。本地固定日历服务提供一项带 ID 的日程；只允许预置连接名、回环地址和只读 scope。动作 `connect_calendar`、`check_calendar`、`disconnect_calendar`；工具 `query_calendar`。连接检查与查询是两次不同操作，给出失联／未授权的恢复入口。
- [ ] MCP 选做以同一日历服务为数据源，通过固定适配器实际完成初始化、列工具、调用工具。只支持内置适配器，不接受用户提供命令或服务器 URL。API 必做可单独发版；适配器未通过相同用例前，不展示选做入口。
- [ ] `connector_read_verified` 匹配当前授权的服务侧回执与活动 ID。新增 `test_activity_connectors.py`：拒绝、断连、重连、连接通过但无查询均有独立断言；用本地 HTTP 往返验证读取，不用固定字符串充当响应；浏览器覆盖第一次设置连接和修复失败。

### E · 08 RAG：引用必须能打开，也必须支持回答

- [ ] 新增 `content/lessons/08-retrieval/`、`activities/retrieval.py` 与证据查看组件。包内放当前手册、明确标记的旧版和干扰通知。按标题与段落构建有版本的索引；首版中文词表／字符二元组检索，取前 3 段，不要求 embedding 或向量数据库。工具 `search_passages` 只检索该轮已选材料（页面引导选择成套材料）；返回 source_id、passage_id、版本、摘录，点击查看上下文。
- [ ] 两轮结果用 `answer_with_sources` 工具记录结构化回答（事实值、证据段落，或“依据不足”）；只有本次检索真正返回的段落可引用。验收器 `retrieval_grounded` 对照有效条款、值和无依据题。新增 `test_activity_retrieval.py`：旧版先命中、相似无关段、伪引用、空结果、未选材料及同义问法均可复测；浏览器能从答案打开对应段落。无需学生手填段落编号。

### F · 09 Multi-Agent：串行角色，留可查交接

- [ ] 新增 `content/lessons/09-collaboration/`、`activities/collaboration.py` 与三栏或顺序排列的初稿／复核意见／修订稿视图。学生显式启动这一轮；运行前说明最多三次角色推理及所选模型。一个 Run 内固定起草→复核→修订三个阶段，共用原执行槽和取消、预算机制，不启动三个后台 Run。角色使用分别构造的上下文；只有复核员初始可读更正通知。
- [ ] 保存阶段 ID、材料引用、上一阶段产物引用和最终稿；复核不是同一串聊天中替换角色标题。验收器 `handoff_applied` 核对可追溯链以及最终地点。新增 `test_activity_collaboration.py`：缺交接、未采纳有效更正不通过；第二阶段失败或取消后不得运行第三阶段；不自动重试模型；按实际调用计量。浏览器可定位“意见已出现但最终稿未修改”的具体问题。

### G · 10 Scheduling / Recovery：独立交付调度、恢复与对账

- [ ] 新增 `content/lessons/10-scheduling/`、`activities/scheduling.py`、独立 Alembic 迁移及模拟时钟／练习收件箱视图。动作 `arm_schedule`（冻结已确认的本地投递内容与授权范围）、`advance_clock`、`replay_occurrence`、`resume_delivery`。只允许每周一上海时间 08:00、仅本实验收件箱；不得改 OS 时间、启动系统计划任务或在无人同意时调用付费模型。
- [ ] 存储 occurrence 唯一键 (attempt_id, schedule_id, scheduled_at_utc)，收件箱按 occurrence_id 唯一。状态为 pending、retry_wait、delivered、stopped、needs_review；发生项及首次入队用事务，投递后凭同一键对账。可确认未写入的临时错误最多 3 次（首投、+1 分、再 +2 分）；永久错误停止，结果不明先查收件箱。启动恢复只恢复已授权的练习动作；重置后旧调度不再产生副作用。重复观察不推进时钟。
- [ ] `schedule_recovered_once` 用[时刻表](../specs/2026-12-01-eleven-lessons-design.md)的必做路径打分；选做耗尽重试不能成为正式门槛。新增 `test_activity_scheduling.py`：07:59 零投递、08:00 首败、08:01 成功、重复触发、并发推进、跨周、重启、回执丢失、三次停止以及人工恢复；核对收件箱行数和模型调用数。浏览器点三次就能观察首败、恢复与重放，无需真实等待。

### H · 11 Engineering：部署可访问的本地课程应用

- [ ] 新增 `content/lessons/11-engineering/`、`activities/deployment.py`、`practice_services/course_assistant/` 和实例控制视图。学生选模板、材料、工具和授权策略生成不可变配置包；`deploy_release` 从登记的模板版本启动受控子进程，只绑定回环随机端口，支持 `restart_instance`、`stop_instance`。由同源代理提供实例访问入口；限制实例数、超时、清理孤儿进程。仅执行仓库自带启动器，配置包不能指定命令或代码。
- [ ] 公布面向“另一个使用者”的启动、输入、检查、停止四步说明。验收材料来自未出现在实例模板里的独立通知；新会话显式选择正式模型并确认，模型访问经父服务授权通道，实例包不含 Key。校验通知产生的待办经批准实际保存。重启创建新进程，用服务端探活与实例读取的产物摘要验证持久化，不能读前端缓存来判定成功。
- [ ] `deployment_reproducible` 检查版本、探活、同一实例的独立任务和重启后摘要。新增 `test_activity_deployment.py`：启动失败、端口占用、拒绝写入、重启后无文件、同名但不同版本均不能假通过；另测停止后端口释放。浏览器用两个独立 context 走完发布与使用。回滚留给选做，云部署不列作发布条件。

C–H 中 `activities/` 相对 `apps/api/src/agent_school/`，测试文件相对 `apps/api/tests/`；各关新增对应 `tests/e2e/<能力>.spec.ts`。每关提交一次从公开课件生成、工具运行、草稿恢复、正式提交到导出的纵向改动；不要先合并七套未接线的 manifest。

## 每批验证、文档和退出条件

在对应目录执行以下命令；命令与仓库 CI 对齐。每项失败先修复再推进，不用旧分支数字代替本次结果。

| 目录 | 命令（顺序执行） | 合格证据 |
|---|---|---|
| contracts | `npm ci`；`npm run validate`；`npm run types` | 新旧包、HTTP 及事件样例通过；首次生成的 types.d.ts 纳入变更，提交后再生成执行 `git diff --exit-code -- types.d.ts` 为空。 |
| apps/api | `uv sync --locked`；`uv run ruff check --config pyproject.toml src tests`；`uv run ruff format --check --config pyproject.toml src tests alembic`；`uv run pytest -q` | 对应活动用例先红后绿，全量通过；Linux、Windows × Python 3.11、3.12 均通过；迁移用旧库副本验证。 |
| apps/web | `npm ci`；`npm run format:check`；`npm run typecheck`；`npm test`；`npm run build`；`npm run test:e2e` | 演示可无 Key 体验；正式调用边界正确；所有已发布关的 Tips、历史、刷新和导出回归通过。浏览器测试环境依仓库配置准备 Chromium/Chrome。 |

每个 PR 更新 [用户指南](../../user-guide.md)、[项目状态](../../project-status.md)与[接口变更记录所在的契约说明](../../../contracts/README.md)；涉及运行或部署时再更新[后端交接](../../backend-handoff.md)与启动／停止说明。PR 贴出至少一个成功和一个失败用例，以及实际跑过的环境。脚本模型覆盖逻辑；在有预算和明确同意时用真实模型抽测 05 修改计划、08 引用、09 交接、10 不重复计费及 11 独立任务，记录模型标识和结果，不记录密钥。没有实测的部分标为未验证。正式课程发布以前，浏览器、迁移、旧版本回归、人工初学者试用均需有记录；阻塞仅推迟该关，不提前展示入口。若已发布课件发现问题，停止新尝试的入口或发修正版，不删除或覆盖旧成绩。
