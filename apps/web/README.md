# Agent Practice Lab Web

本地可体验十一关。前四关练习说清任务、提供资料、使用工具和核查授权结果。第五关练习在条件变化后调整计划并预演，第六关练习批准、跨会话读取和删除长期偏好。各关版本、草稿恢复与记录导出见[当前版本索引](../../docs/project-status.md)。

第 7–10 关依次练习连接工具、按原文核对回答、分工复核、定时执行与故障恢复。第 11 关由学生为自己设计一套简易 Harness。学生要选定一项反复要做的任务，约定输入、输出、操作权限和停止条件，再换一份新输入验证这套流程能否复用。详见[十一关课程设计](../../docs/superpowers/specs/2026-12-01-eleven-lessons-design.md)。

Next.js App Router + TypeScript。课程、评分和身份通过现有后端获取，页面不复制正式评分逻辑，不修改已发布课程。

十一关当前版本都通过 `GET/PUT /attempts/{attempt_id}/reflection-draft` 恢复和保存作答。按实训绑定的课件版本选择表单，保存冲突时保留本地编辑。第一关 1.3.0 使用 `BriefReflectionForm` 和 `BriefReflectionAnswers`，自动带入两轮完整对话，学生选择判断并写一句依据。小变式选做，不计分。旧实验沿用原单选或四步复盘。详见[精简验收](../../docs/brief-reflection-2026-10-30.md)和[复盘接入说明](../../docs/reflection-assessment-backend-handoff.md)。

从仓库根目录安装：`npm --prefix apps/web ci`。使用 `scripts/start.ps1` 一起启动前后端；原启动器已支持本目录的 `npm run dev -- --hostname … --port …`。

```powershell
cd apps/web
npm run typecheck
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

浏览器测试要求先 `uv sync --project apps/api --locked` 创建后端环境，使用 3100（Web）、8100（API）、8101（本地脚本模型）端口及新建的临时数据目录。测试进程结束时仅停止其创建的子进程；不会读取学生 Key 或修改日常学习数据库。可通过 `AGENT_SCHOOL_TEST_PYTHON` 指定项目 Python。

私有服务端变量由启动器提供：`AGENT_SCHOOL_API_ORIGIN`、`AGENT_SCHOOL_FRONTEND_ORIGIN`、`AGENT_SCHOOL_LOCAL_TOKEN`。绝不添加 `NEXT_PUBLIC_` 前缀，也不把令牌写进 .env 或 URL。代理校验实际 Host 与写请求 Origin，覆盖浏览器的同名内部令牌头，并流式透传 SSE 与附件响应。

[接口契约](../../contracts/README.md) v0.1.0 包含 43 个 HTTP 操作、190 个 schema 和 11 类 SSE 事件。`src/lib/types.ts` 直接复用生成类型。新接口在契约中定义并重新生成 `contracts/types.d.ts`，不手改生成类型。服务端决定权限、状态和 `Submission.passed`。

`components/key-manager.tsx` 管理 Key 与模型；`components/learning-status.tsx` 统一日期和通关展示；`lib/api.ts` 保留结果不明确时的幂等键，操作体缓存只保留 SHA-256 指纹，不保留 Key 明文。Key 不写入 localStorage/sessionStorage。服务商建议不等于认证成功；模型列表不等于文本和工具兼容检查通过。

当前测试与 CI 证据统一记录在[版本索引](../../docs/project-status.md)，本次冗余样式清理见[清理记录](../../docs/cleanup-2026-10-26.md)。浏览器测试使用脚本模型和虚构凭据；Ubuntu CI 使用运行器预装 Chrome，本地默认使用 Playwright Chromium，也可设 `PLAYWRIGHT_CHROMIUM_CHANNEL=chrome`。不要在日常 dev 使用的同一 .next 中执行 build。

## 活动面板与续做

`src/components/workshops/` 根据活动类型展示日历、引用、交接、时钟和设计面板。第六至十一关每轮带上 `expected_activity_revision`，第九关每次开始前确认 `role_consent`。活动按钮提交独立操作，刷新只读状态。第十一关的保存卡展示待写入的内容，工具执行完成后再打开文件核对。见[接入细节](../../contracts/workshops.md)和[验证记录](../../docs/workshops-2026-12-29.md)。

## 当前交互与验收

DeepSeek 申领提示按当前模型连接检查显隐。导读与主任务对齐。Ctrl+Enter 复用发送校验，首次使用后只保留键位标记。点击下一步或提交时列出缺失项，标记字段并聚焦首项，补齐后自动清除。运行中或只读时禁用提交，校验失败不调用验收。

前四关首次生成本轮 Tips 需单独确认模型和费用，重看时读取已保存的建议。第五至十一关展示本地核对问题，展开时不调用模型。Tips 不参与评分。

十一关当前版本正式提交均需在 `assessment` 中发送已通过检查的 `profile_id`、`expected_profile_revision` 和 `consent: true`。重新打开实训后需重新同意费用。第二至四关 1.1.0 另传 `learning_reflection`。第五至十一关 1.0.0 将草稿中的 `learning_reflection` 映射到 `answers.explanation`，随 `kind: "activity_review"` 和 `activity_revision` 提交。

服务端先检查客观证据，全部必要项满足后才调用验收模型。页面展示逐项检查和 `model_assessment`。模型不可用时验收未完成，演示结果不计正式通关。见[模型验收](../../docs/model-assessment-2026-10-27.md)与[缺失项交付](../../docs/form-validation-2026-10-27.md)。
