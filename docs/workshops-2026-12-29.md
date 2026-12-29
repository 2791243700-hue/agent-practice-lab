# 第 07–11 关本地验证与交接

2026-12-29 · 在 `0461c61` 的基础上接通第 07–11 关前端、后端、验收和导出。旧版课件继续按原版本使用。

[新手使用说明](user-guide.md) · [课程与版本](project-status.md) · [实施清单](superpowers/plans/2026-12-01-eleven-lessons.md) · [活动接入说明](../contracts/workshops.md)

## 怎样试一遍

依赖已安装时在仓库根目录运行 `.\scripts\start.ps1 -Demo`，打开启动器显示的网址，点「查看学习路线」。在导读页选择「先试试无 Key 演示」。切换到正式模式需另建正式实训，并自行配置已通过连接检查的模型。演示成绩独立保存。停止时运行 `.\scripts\stop.ps1`。

想直接检验毕业作品，可以进入第十一关。先用“课程通知”模板保存规则，用完整的一条待办生成文件，打开核对。再重开这一版，换一件事，故意不写截止时间。补齐后再次发送、批准并核对。对照 A、B 的两张记录，检查暂停前有没有写入、补充来源是否清楚、两次保存是否分别征得同意。

## 必做和应当被拦住的情况

| 关卡 | 通过前要看到什么 | 要拦住的错误或支持的恢复 | 相关自动化测试 |
| --- | --- | --- | --- |
| 07 日历 | 授权、连接检查和本次 API 查询回执 | 只有连接成功、授权已撤销、回执伪造都不够。可重连，选做 MCP 对照 | [后端](../apps/api/tests/test_activity_connectors.py) · [浏览器](../tests/e2e/connectors.spec.ts) |
| 08 引用 | 在现行手册里确认预约期限，遇到人数无据时追问 | 不接受旧版、海报人数、伪造引用、未选资料或与工具相矛盾的回答 | [后端](../apps/api/tests/test_activity_retrieval.py) · [浏览器](../tests/e2e/retrieval.spec.ts) |
| 09 交接 | 同一轮初稿、复核及修订能相互追溯，保留时间并采纳更正 | 缺少来源时暂停。复核失败或取消不再修订。终稿用旧地点、改时间、取消活动均不能算完成 | [后端](../apps/api/tests/test_activity_collaboration.py) · [浏览器](../tests/e2e/collaboration.spec.ts) |
| 10 恢复 | 第一周首投失败、重试成功、重放后同一期仍一封 | 暂时失败有次数限制，永久故障停止，结果不明先对账。选做可回到已完成的必做记录 | [后端](../apps/api/tests/test_activity_scheduling.py) · [浏览器](../tests/e2e/scheduling.spec.ts) |
| 11 自用设计 | 同一版规则、两份材料、B 暂停与补充、两次独立批准和文件读回 | 输入重放、混用版本、提前写入、拒绝后写入、文件不符不能计成绩。重启后可恢复暂停任务 | [后端](../apps/api/tests/test_activity_harness.py) · [浏览器](../tests/e2e/harness.spec.ts) · [本机实例](../apps/api/tests/test_activity_deployment.py) |

五关都要求学生结合操作写一句判断。正式提交由服务端先检查证据，通过后才依本次授权调用一次验收模型。模型需要给出与实训证据对应的判断，异常时保留未完成记录。前端只按 `Submission.passed` 认定正式通过。更改用于验收的实训设置、运行或活动记录后，需要重新勾选费用同意。

## 界面实录

以下截图来自虚构练习材料，覆盖桌面与手机宽度。

- [日历查询和 MCP 回执](screenshots/workshops/07-calendar-1440.png) · [检索与原文核对](screenshots/workshops/08-sources-1440.png)
- [三阶段交接](screenshots/workshops/09-handoff-390.png) · [重试和收件箱](screenshots/workshops/10-recovery-390.png)
- [设计规则](screenshots/workshops/11-design-390.png) · [缺项暂停](screenshots/workshops/11-pause-1440.png) · [两份产物对照](screenshots/workshops/11-compare-1440.png)

## 实现边界

- 课件在 [content/lessons](../content/lessons)。当前有 17 个版本包，目录按 ID 归并为 11 关。新增包从 1.0.0 开始，正式验收标准为 1.4.0。第 01–06 关已发布材料、版本和旧成绩保留。第 03 关演示遇到未知编号会提示核对，第 04 关读到材料后才提供工具所需事项编号。
- [前端活动面板](../apps/web/src/components/workshops)呈现引导、失败反馈、回执与下一步。浏览器仅使用同源 `/api/v1`。第 05–11 关使用本地核对提示。草稿保存学生的复盘文字，活动按钮完成后由服务端保存当前状态。尚未确认的设计、材料和输入框内容应先完成操作再离开页面。
- [后端活动模块](../apps/api/src/agent_school/activities)检查每一步的前置条件、归属和修订号。第七关使用真实的本机 HTTP 请求访问虚构日历。第八关在选定段落中做本地字符检索。第九关由两个角色完成三个阶段，最多三次角色推理。第十关只推进练习时钟，不向外发信。
- 第十一关使用受限的声明式模板，适合把一件事的原始信息整理成清单或表格。支持 2–6 个栏目，任选原文定位、生成前复核、固定提醒和每周复用提示。每周提示只在实训和学习记录内展示。设计修改生成新版本，A、B 分别验证后还能换个人材料再用。保存须每次批准，只有收到工具成功事件才能显示写入成功。
- [本机选做程序](../apps/api/src/agent_school/practice_services/course_assistant/worker.py)限一个实例，使用回环随机端口。通过同源活动动作发布、检查、重启、切回旧版或停止。只负责输入检查和文件读回。模型、授权与实际文件写入由父服务管理。关闭父进程后实例自行退出。不能在模板里写命令、指定外部主机或部署到公网。
- 学习记录 ZIP 中的 `学习摘要.md` 便于学生阅读。`learning.json` 保留当前活动及历次冻结证据。第十一关还包含 `harness/versions.json` 与文件。导出无需模型调用。请勿把存在个人内容的学习包或本机数据库上传到仓库。

## 升级与恢复

旧版标签为 `backup-six-lessons-0461c61`。切换时按[回退说明](rollback-six-lessons.md)准备独立数据副本。

1. 升级已有环境前，等任务和审批结束，备份本地 SQLite、`snapshots` 和 `workspaces`。运行中的数据库要用 SQLite 备份接口，或正常停服后备份整个数据目录。
2. 启动器自动执行 [0002_practice_inbox](../apps/api/alembic/versions/0002_practice_inbox.py)。第十关按实训、调度与计划时刻保证一期唯一，收件箱按发生项唯一。其他新增活动沿用现有存储。新课程首次导入后按版本归档。
3. 本地用六关旧库副本做两次启动，再比对实际升级前后的原有数据行、事件和文件。原内容一致，SQLite 完整性与外键检查通过。[升级和导出测试](../apps/api/tests/test_workshop_upgrade.py)覆盖旧版续做、提示、提交、历史与导出。
4. 如需切回六关代码，先停止新程序，另存当前数据，给旧程序配套使用升级前的备份。新旧工作区各用各自的数据目录，避免旧程序处理新课件和新活动。

## 本机验证

Windows、Python 3.12.16、Node.js 22.18.0、Next.js 16.4.5。使用项目已安装的锁定依赖、独立构建目录与临时浏览器测试库。

| 检查 | 本次结果 |
| --- | --- |
| Ruff 检查与格式 | 通过 |
| pytest | 首轮本机全量 343 项通过。补充 1 项中文时间回归后共 344 项，跨平台结果以 [PR #20 的检查](https://github.com/2791243700-hue/agent-practice-lab/pull/20/checks)为准 |
| OpenAPI、事件和课件 | 43 个操作、190 个 schema、64 个 HTTP 示例、14 组事件场景、11 类事件，479 项结构检查通过 |
| 重新生成类型 | 与 `contracts/types.d.ts` 逐字节一致 |
| 前端格式、TypeScript、单元测试 | 通过，20 项单元测试全部通过 |
| Next.js 生产构建 | 通过 |
| Playwright 全量 | 109 项通过，含 1440 和 390 像素宽度、新关无 Key 操作、脚本模型正式正反例和历史记录 |
| Windows 启动器 | 独立端口 3200/8200 冒烟通过，确认目录 01–11 顺序与首页 HTTP 200。常用端口 3000/8000 已验证代理、课程入口与导读 |
| 六关版恢复演练 | 从旧版标签解包，使用独立依赖和升级前的数据副本在 3300/8300 启动。首页和第六关导读 HTTP 200，旧实训、运行和提交通过接口读回。逐条比对原数据库记录、事件、快照和工作区文件，结果一致。两套服务同时运行，各自展示 6 关和 11 关 |

在 `contracts` 执行 `npm run validate` 和 `npm run types`。在 `apps/api` 执行 `uv run ruff check --config pyproject.toml src tests`、`uv run ruff format --check --config pyproject.toml src tests alembic` 和 `uv run pytest -q -p no:cacheprovider`。前端命令见 [Web README](../apps/web/README.md)。Windows 另可用 `npm run test:launcher`。生产构建与运行中的开发服务应使用独立目录。

### 验证范围

[SDK 测试](../apps/api/tests/test_workshop_assessment.py)与[五关正式模式浏览器测试](../tests/e2e/zz-workshops-live.spec.ts)使用本地脚本模型、虚构数据和模拟凭据。每关先提交无关说明，确认未通过，再改为有依据的复盘，确认通过并保留两次历史。未使用学生的真实 Key，也未产生外部模型费用。脚本结果不能证明所有模型都能稳定输出或判分。

首轮 Windows Python 3.11 检查中，有提交记录的学习包导出异常。模拟只接受 ASCII 格式的日期函数可复现。学习摘要已改为直接拼接上海时间的月、日、时和分，新增跨年及补零测试。在该限制下重跑的 12 项导出用例均通过。

真实模型小样本与两名新手独立体验仍待验证。真人试用应分别记录正常操作和失败后的卡点，包括能否找到原文、判断结果是否重复、重开自己的设计和补齐缺项。
