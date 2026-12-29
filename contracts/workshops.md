# 第 07–11 关活动接入

本地版沿用 v0.1.0 的 43 个 HTTP 操作与 11 类 SSE 事件。字段和枚举以 [OpenAPI](openapi.json)、[事件](events.schema.json) 和 [课件](lesson.schema.json) 为准。可直接对照 [HTTP 样例](examples/http.json) 与 [TypeScript 类型](types.d.ts)。页面只访问同源 `/api/v1`。

## 打开、操作和恢复

1. 按 `Attempt.lesson_version` 读取导读与材料。第 05–11 关用 `GET /attempts/{attempt_id}/activity` 恢复当前活动。01–04 没有这个状态，返回 404。第 07–11 关根据 `kind` 显示面板。`next_step` 说明下一步，`can_run` 控制能否发起任务，`ready_to_submit` 表示已具备客观验收条件。`notice` 用于反馈上次操作。
2. 活动按钮向 `POST /attempts/{attempt_id}/activity/actions` 发送 `{expected_revision, action}` 和 `Idempotency-Key`。每次只做一个动作。用返回的状态更新界面。读取、重开页面和查看历史都不推进流程。
3. `POST /runs` 用 `expected_attempt_revision` 核对实训设置。第 06–11 关另传 `expected_activity_revision`，第 09 关还要本次确认 `role_consent: true`。正式模式使用已连接配置，演示模式传 `profile_id: null`。跨标签页冲突时保留用户输入，重读设置与活动，核对后再操作。
4. 同一请求重放须保持原键和请求体，不能用新键自动重试结果不明的计费调用。重连 SSE 时沿用同一运行 ID 和最后看到的事件序号。按运行和序号去重。终态后重新获取活动、产物和记录。活动修订号、实训修订号和草稿修订号相互独立。

例如第七关可以先发送下列动作。完成后读取新的 `revision`，再发送 `check_calendar`。

```json
{
  "expected_revision": 0,
  "action": { "kind": "connect_calendar", "scope": "read", "adapter": "api" }
}
```

## 各关动作与服务端核对

| 关卡和 kind | 接受的 action.kind | 核对内容 |
| --- | --- | --- |
| 07 `connectors` | `connect_calendar`、`check_calendar`、`disconnect_calendar`、`simulate_outage`、`try_mcp`、`use_api` | `scope` 为 `read` 或 `deny`。固定本机日历。`query_calendar` 要有当前只读授权、成功检查和服务端实际查询回执。重新授权后旧结果不能代用。MCP 使用内置适配器。 |
| 08 `retrieval` | `verify_passage` 带 `passage_id` | `search_passages` 只检索该轮所选材料。`answer_with_sources` 的引用限同轮命中的段落。核实现行条款、学生核对动作与访客问题的依据不足处理。 |
| 09 `collaboration` | `set_review_source` 带 `with_source` | 一个运行分起草、复核和修订三阶段。分开构建各自看到的资料，核对相邻阶段的引用、更正来源、终稿地点和时间。失败或取消不继续下一次角色调用。 |
| 10 `scheduling` | `arm_schedule`、`advance_clock`、`replay_occurrence`、`resume_delivery`、`disarm_schedule`、`restore_schedule` | 取已完成的 `run_id`、`fault` 和 `confirm: true` 授权本地周报。人工恢复需 `confirmed: true`。按本期唯一标识检查首败、重试、重放和收件箱唯一记录。选做结束后可恢复必做。 |
| 11 `harness` | 见下表 | 设计、输入、产物和授权均按实训及设计版本关联。两次必做必须为独立任务，分别有实际文件和核对记录。 |

第十关 `fault` 可取 `temporary`、`persistent`、`permanent`、`receipt_lost`。按上海时间周一 08:00 首投，临时失败后最多在 08:01、08:03 各试一次。永久错误直接停下，回执不明先查收件箱。每一期按 UTC 时刻唯一，练习时钟不会改系统时间或触发模型调用。

## 第十一关的规则与文件

| 场景 | 动作 |
| --- | --- |
| 保存和重开 | `save_harness` 带 `config` 创建新版本。`reopen_harness` 带 `version` 重开已保存的版本。 |
| 材料 | `prepare_input` 带 `case`（`A`、`B`、`personal`）和与设计栏目对应的 `values`。按配置可传 `source_text`。使用 `supplement_input` 补缺，`revise_input` 修正，`review_input` 确认选做复核。 |
| 核对和失败 | `check_output` 按 `case` 读回同一输入的实际文件。根据恢复规则和反馈使用 `acknowledge_failure`。 |
| 本机选做 | `deploy_release` 选择保存过的版本，再发旧版即可回滚。`probe_instance`、`instance_input`、`restart_instance`、`stop_instance` 仅操作内置受控程序。 |

`HarnessConfig.fields` 有 2–6 栏。`format` 选择表格或列表，`approval` 固定为 `each_write`，`missing` 固定为 `ask`。`extras` 可开启来源核对、人工复核、每周提示和本地核对便签。实例只运行预置模板，不接受命令、文件路径或远程地址。

工具 `save_harness_output` 只接收 `rows`。服务端核对字段、来源、顺序和本次值后生成 `HarnessWritePreview`。授权卡展示的是服务端生成的 `case`、`version`、`destination` 和 `preview`。不能将授权对象的参数当成模型原始工具参数。按 `run_id` 和 `call_id` 匹配批准与工具完成事件。`approved` 仅表示学生同意。必须等 `tool.completed` 中 `result.status=ok` 才能提示写入完成。拒绝、取消、过期、文件出错或新输入都不能复用上次批准。

## 作答、评阅与导出

第 05–11 关草稿保存 `{kind:"activity_review", learning_reflection}`。提交时 `answers` 改用 `{kind:"activity_review", activity_revision, explanation}`。第 07–11 关正式评阅使用 `rubric_version=1.4.0`。提交另需 `assessment` 中的配置 ID、配置修订号和本次费用同意。通过客观检查后才发起评阅，服务端同时核对说明与实际证据。无效响应、超时或无依据不能判正式通过。只使用 `Submission.passed` 展示正式成绩。第 05–11 关提示均为本地问题，重看无需调用模型。

`Submission.evidence` 中 `kind=activity` 保存提交时状态，`learning.json.activity` 保存导出时状态。第十一关 ZIP 另含 `harness/versions.json`。活动版本变更不改写历史证据。导出可能包含学生填写的任务、材料和文件，请由学生自行保管。
