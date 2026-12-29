# Agent Practice Lab · Agent 入门实训平台

面向第一次接触 Agent 的学习者。课程最终目标是**为自己常做的一件事设计一个简易 Harness**。学生决定 Agent 读什么、按什么顺序做、何时停下来问人、如何核对成果，再用两份不同的输入验证同一套规则能否复用。

**2026-12-29 十一关版**已开放十一关，支持按关进入和继续实训。可先用无 Key 演示走完整个流程，再用自己的模型做正式实训。第十一关可以保存、重开和修改自己设计的规则。更改规则会生成新版本，原来做过的两次验证仍可回看。

第一关 1.3.0 的必做任务是两轮对话和一句复盘，小变式选做。第二至四关当前为 1.1.0。验收流程见[新手使用说明](docs/user-guide.md)，兼容范围与发布验证见[版本索引](docs/project-status.md)。

## 本地启动（Windows）

需要 Node.js 22+、Python 3.11/3.12 和 uv。在仓库根目录：

```powershell
uv sync --project apps/api --locked
npm --prefix apps/web ci
.\scripts\start.ps1
# 打开启动器显示的 http://127.0.0.1:3000
# 停止：.\scripts\stop.ps1
```

无需 Key 即可阅读课程。正式运行时，到“模型设置”添加自备 Key，确认服务商，获取模型列表后选择模型并主动检查连接。DeepSeek、OpenAI 自动填写官方地址；其他兼容接口保留自定义地址和手动模型入口。Key 格式只用于建议，无法判断时需选择服务商；不会逐家试探。连接检查最多调用模型三次，可能消耗额度。不要把 Key 发到聊天或 PR。启动器自动将同一私有令牌交给前后端，不能只单独运行 npm dev。首次页面启动较慢时稍等后刷新。

使用 `scripts/start.ps1 -Demo` 可开启无 Key 演示；演示记录始终不计正式通过。安装、恢复、错误排查见[新手使用说明](docs/user-guide.md)；开发检查、截图见[前端验证](docs/frontend-validation.md)；真实模型测试见[独立实测记录](docs/live-model-validation.md)。

### 从六关版升级或切回旧版

旧版代码固定在 [backup-six-lessons-0461c61](https://github.com/2791243700-hue/agent-practice-lab/tree/backup-six-lessons-0461c61)。首次启动十一关版会升级数据库。已有学习记录的用户请先停服备份数据。要恢复旧版，请把旧代码和升级前的数据副本放在独立目录，保留新版记录。见[回退步骤](docs/rollback-six-lessons.md)。

## 使用范围

首页按已发布课程计算学习进度。新版课程以客观证据和模型内容评分共同决定正式通过，提交前确认调用范围与费用。每关保存当前版本的复盘或核对作答。旧版本继续沿用原验收规则。

- 本地运行、浏览器操作；学生自行申请并配置模型服务 API Key。
- 使用统一教学 Agent，每关先读介绍，再实践并查看反馈。
- 验收结合真实操作过程、任务结果和概念理解；模拟运行不计正式通过。
- 登录和线上部署保留扩展接口，首版不建设账号系统或云端服务。

## 从一句指令到一套自己能用的规则

| 关卡 | 动手做什么 | 从哪里确认做对了 |
| --- | --- | --- |
| 01 说明任务 | 先尝试一次，再补充一个要求 | 比较两轮回答，看新要求有没有生效 |
| 02 提供材料 | 选好通知，让 Agent 找到截止日期 | 对照读取记录和通知原文 |
| 03 使用工具 | 让 Agent 用课程编号查询资料 | 对照查询参数和实际返回值 |
| 04 管理权限 | 先拒绝一次保存，修改后再授权 | 打开实际写入的文件核对 |
| 05 调整计划 | 已查好时间后换教室，重新预演 | 核对预约与通知顺序，保留已确认的空档 |
| 06 使用记忆 | 保存偏好，在新会话使用，再删除 | 再开会话，检查本轮读取记录 |
| 07 连接日历 | 授予只读权限，检查连接，再查课程汇报 | 打开本次查询的日历回执 |
| 08 检索依据 | 问预约期限，再问访客人数 | 核实现行条款，发现资料没说的事 |
| 09 协同复核 | 让两个角色起草、复核并修订通知 | 从终稿追溯到更正单 |
| 10 恢复投递 | 推进练习时钟，观察失败、重试和重放 | 同一期有多条尝试记录，收件箱只收到一封 |
| 11 自用 Harness | 设计并保存规则，换两份输入试用 | 对比两个实际文件，验证缺项时暂停、补齐后继续和分别授权 |

从首页「查看学习路线」进入任意一关。想先想清楚自己的任务，可以下载[个人设计单](apps/web/public/harness-design.md)。练习日历、收件箱和定时器都在本机，独立实例仅供第十一关选做。详见[十一关本地验证与交接](docs/workshops-2026-12-29.md)。

## 设计文档

- [本地版设计与架构](outputs/local-agent-learning-design.md)
- [前四关导读](outputs/lesson-introductions.md)
- [十一关课程设计](docs/superpowers/specs/2026-12-01-eleven-lessons-design.md)
- [分阶段实施计划](outputs/local-agent-learning-implementation-plan.md)
- [双人分工与 GitHub 协作](outputs/two-person-github-collaboration-plan.md)
- [v0.1.0 接口契约与调用规则](contracts/README.md)（43 个 HTTP 操作、190 个 schema、11 类事件）
- [机器可读 OpenAPI](contracts/openapi.json)与[生成的 TypeScript 类型](contracts/types.d.ts)
- [后端安装、启动与前端联调](docs/backend.md)
- [后端验证报告](docs/runtime-validation.md)
- [前端向后端开发者交接](docs/backend-handoff.md)

使用 Next.js + TypeScript、FastAPI、AgentScope SDK、SQLite 和 SSE。浏览器只调用同源 `/api/v1`，Next.js 服务端代理转发内部令牌；Key 只在后端内存中保存。前端类型来自 `contracts/types.d.ts`，本次接口更新已补齐 discriminator 映射并删除前端补丁，见[接口更新记录](docs/interface-update-2026-10-26.md)。

多个 Key 可切换、重命名、清除或删除；重启需重新输入 Key，环境重置保留 Key 与模型选择。列表成功不等于工具兼容，正式运行要求连接检查通过。模型调用、正式评分和演示分别记录；最新验证见[版本索引](docs/project-status.md)。

## 双人协作

| 角色 | 主要负责 |
| --- | --- |
| A | 前端页面、课程内容、模拟接口、浏览器测试和使用说明 |
| B | 后端接口、Agent 执行、数据存储、工具授权、规则评分和启动脚本 |

原版及 Key/工作区功能、统一复盘、接口映射与通知修复均已合并。开发以 main 为基线；接口、评分或课件变更同步契约、版本与测试，具体交付及验证见[版本索引](docs/project-status.md)。

```powershell
git clone https://github.com/2791243700-hue/agent-practice-lab.git
cd agent-practice-lab
git switch main
```

上述命令获取远端主分支。第 07–11 关合并前，可用 `git switch feat/lessons-07-11-personal-harness` 切到十一关分支。后端在 apps/api 执行 uv sync --locked 安装依赖，Windows 从根目录运行 scripts/start.ps1 启动；详细环境、令牌和接入说明见后端文档。第二名开发者需要仓库写权限才能直接推送分支，也可通过 fork 提交 PR。

## 代码组织

```text
apps/web/        Next.js 前端、同源代理、前端依赖锁文件
apps/api/        后端与 Agent（已实现）
content/lessons/ 十一关导读、材料和版本化模板
contracts/      HTTP 与事件契约、生成类型和校验工具（当前已有）
tests/e2e/      浏览器验收
scripts/        Windows 本地启停
outputs/        已确认的设计与计划（当前已有）
```

API Key、个人连接信息、实验数据、数据库和日志不进入源码仓库。运行时凭据按设计仅保存在后端进程内存。
