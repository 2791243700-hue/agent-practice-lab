"use client";
import { useCallback, useId, useLayoutEffect, useState } from "react";
import { CheckCircle2, CircleAlert } from "lucide-react";
import { pathId } from "@/lib/api";
import { sourceName, taskName } from "@/lib/tool-text";
import type {
  Attempt,
  Event,
  Lesson,
  Profile,
  Run,
  Schema,
  Submission,
} from "@/lib/types";
import { dateTime, ErrorBox, useAction } from "./ui";
import { ConversationReview } from "./conversation-review";
import { usePracticeDraft } from "@/lib/use-reflection-draft";
import { BriefReview } from "./brief-review";
import type { Workshop } from "./workshops/types";
import { WorkshopSummary } from "./workshops/summary";
import { PlanningPanel, PlanningSummary } from "./planning-panel";
import { MemoryPanel, MemorySummary } from "./memory-panel";
import {
  focusValidationField,
  validationAttributes,
  ValidationSummary,
  type ValidationIssue,
} from "./form-validation";

export type AssessmentSubmission = {
  assessment?: Schema["AssessmentConsent"];
  learning_reflection?: string;
};

function evidenceLabel(id: string) {
  if (id.startsWith("event:")) return "对话或工具记录";
  if (id.startsWith("input:")) return "你的任务说明";
  if (id.startsWith("file:")) return "提交时的文件";
  if (id.startsWith("activity:")) return "实训操作记录";
  if (id.startsWith("challenge:")) return "变式材料";
  return id === "student:reflection" ? "我的核对说明" : "提交的答案";
}

function AnswersSummary({ answers }: { answers: Schema["Answers"] }) {
  if ("kind" in answers)
    return <p>我的判断 · {answers.explanation || "未填写"}</p>;
  if ("facts" in answers)
    return (
      <ul>
        {answers.facts.map((f, i) => (
          <li key={i}>
            {taskName(f.task_id)} · {f.due_date} · {sourceName(f.source_id)}
          </li>
        ))}
      </ul>
    );
  if ("course_id" in answers)
    return (
      <p>
        {answers.course_id} · {answers.session_date} · {answers.room}
      </p>
    );
  if ("option_id" in answers)
    return <p>当时选择的选项 · {answers.option_id}</p>;
  return <p>本项按操作记录和文件核对，无需额外作答。</p>;
}

export function SubmissionFeedback({
  submission,
  onViewEvent,
}: {
  submission: Submission;
  onViewEvent?: (runId: string, seq: number) => void;
}) {
  const title =
    submission.model_assessment?.status === "unavailable"
      ? "模型验收未完成，请检查后主动重试。"
      : submission.passed
        ? "正式通过，做得有依据。"
        : submission.mode === "demo"
          ? submission.evaluation_passed
            ? "演示检查通过 · 不计正式完成"
            : "演示仍有待补充项 · 不计正式完成"
          : "还差几步，按反馈继续尝试。";
  return (
    <div className="feedback" data-testid="submission-feedback">
      <div className={`feedback-title ${submission.passed ? "passed" : ""}`}>
        {submission.passed ||
        (submission.mode === "demo" && submission.evaluation_passed) ? (
          <CheckCircle2 size={23} />
        ) : (
          <CircleAlert size={23} />
        )}
        <div>
          <h3>{title}</h3>
          <p>
            <time dateTime={submission.created_at}>
              {dateTime(submission.created_at)}
            </time>
          </p>
        </div>
      </div>
      {"kind" in submission.answers &&
        submission.answers.kind === "reflection" &&
        !submission.model_assessment && (
          <p className="small muted">
            本次采用原版本规则，不含正式模型内容评分。
          </p>
        )}
      {submission.model_assessment && (
        <div className="notice" data-testid="model-assessment-result">
          <strong>{submission.model_assessment.message}</strong>
          <p className="small">
            评分标准 {submission.model_assessment.rubric_version} · 模型调用{" "}
            {submission.model_assessment.usage.model_calls} 次
            {submission.model_assessment.model &&
              ` · ${submission.model_assessment.model}`}
            {submission.model_assessment.error_code &&
              ` · ${submission.model_assessment.error_code}`}
          </p>
          {submission.learning_reflection && (
            <p>我的核对说明：{submission.learning_reflection}</p>
          )}
          {submission.model_assessment.checks.map((check) => (
            <details key={check.criterion_id}>
              <summary>
                {check.passed ? "通过" : "需改进"} · {check.reason}
              </summary>
              {check.suggestion && <p>改进建议：{check.suggestion}</p>}
              {check.citations.map((citation, index) => (
                <blockquote key={index}>
                  {citation.quote}
                  <span className="small muted" title={citation.source_id}>
                    （{evidenceLabel(citation.source_id)}）
                  </span>
                </blockquote>
              ))}
            </details>
          ))}
        </div>
      )}
      {"kind" in submission.answers &&
        submission.answers.kind === "reflection" && (
          <div
            className="reflection-submitted"
            data-testid="reflection-submitted"
          >
            <h3>提交时的复盘答案</h3>
            <p>
              两轮运行：<code>{submission.answers.baseline_run_id}</code> →{" "}
              <code>{submission.answers.revised_run_id}</code>
            </p>
            <p>新增要求：{submission.answers.change.quote}</p>
            <p>
              我的判断：
              {
                {
                  satisfied: "满足要求",
                  partial: "部分满足",
                  unsatisfied: "没有满足",
                }[submission.answers.judgment]
              }
            </p>
            <p>判断依据：{submission.answers.explanation || "未填写"}</p>
            <p>后续指令：{submission.answers.next_instruction || "未填写"}</p>
            {(["before", "after"] as const).map((side) => {
              const answers = submission.answers as Schema["ReflectionAnswers"];
              const citation = answers.evidence[side];
              const runId =
                side === "before"
                  ? answers.baseline_run_id
                  : answers.revised_run_id;
              return (
                <div className="evidence" key={side}>
                  <strong>
                    {side === "before" ? "第一次回答引用" : "改进后回答引用"}
                  </strong>
                  <blockquote>{citation.quote}</blockquote>
                  <span>
                    消息 {citation.message_id} · 事件 #{citation.event_seq} ·
                    码点 {citation.start_offset}
                  </span>
                  <a
                    href={`#event-${runId}-${citation.event_seq}`}
                    onClick={
                      onViewEvent
                        ? (event) => {
                            event.preventDefault();
                            onViewEvent(runId, citation.event_seq);
                          }
                        : undefined
                    }
                  >
                    定位这段原文
                  </a>
                </div>
              );
            })}
            <p>小变式：{submission.answers.challenge.challenge_id}</p>
            <ul>
              {submission.answers.challenge.judgments.map((item) => (
                <li key={item.item_id}>
                  {item.item_id}：
                  {item.decision === "known" ? "通知已说明" : "需要确认"}
                </li>
              ))}
            </ul>
            <p>
              补充要求：{submission.answers.challenge.instruction || "未填写"}
            </p>
            <p className="small muted">
              这份答案在提交时冻结，后续草稿修改不会改变本次记录。
              {submission.model_assessment
                ? "本版本同时检查客观证据与模型内容评分；请结合引用核对模型反馈。"
                : "通过代表基础操作及结构化核对，不表示自由解释质量已自动验证。"}
            </p>
          </div>
        )}
      {"kind" in submission.answers &&
        submission.answers.kind === "brief_reflection" && (
          <div className="reflection-submitted" data-testid="brief-submitted">
            <h3>提交时的一句话复盘</h3>
            <p>
              我的判断：
              {
                {
                  satisfied: "符合",
                  partial: "部分符合",
                  unsatisfied: "不符合",
                }[submission.answers.judgment]
              }
            </p>
            <p>判断依据：{submission.answers.explanation}</p>
            <details>
              <summary>所选两轮对话</summary>
              <p>第一次：{submission.answers.baseline_run_id}</p>
              <p>改进后：{submission.answers.revised_run_id}</p>
            </details>
            <p className="small muted">
              答案已冻结；系统已关联两轮真实对话，后续修改草稿不会改变本次记录。选做练习不影响成绩。
            </p>
          </div>
        )}
      {"kind" in submission.answers &&
        submission.answers.kind === "activity_review" && (
          <div className="reflection-submitted">
            <h3>提交时的一句话复盘</h3>
            <p>{submission.answers.explanation}</p>
          </div>
        )}
      {submission.rules
        .filter(
          (rule) =>
            !(
              rule.rule_id === "model-assessment" &&
              submission.model_assessment?.status === "skipped"
            ),
        )
        .map((rule) => (
          <div className="rule" key={rule.rule_id}>
            {rule.passed ? (
              <CheckCircle2 className="success-text" size={19} />
            ) : (
              <CircleAlert className="amber-text" size={19} />
            )}
            <div>
              <strong>
                {rule.passed ? "已满足" : "需要补充"} ·{" "}
                {rule.required ? "必要项" : "建议项"}
              </strong>
              <p>{rule.message}</p>
              {rule.evidence_refs.length > 0 && (
                <details>
                  <summary>查看验收依据（{rule.evidence_refs.length}）</summary>
                  {rule.evidence_refs.map((ref) => {
                    const e = submission.evidence.find((e) => e.id === ref);
                    return (
                      <div className="evidence" key={ref}>
                        {!e && <span>暂时无法读取这条记录。</span>}
                        {e &&
                          ("file" in e ? (
                            <a
                              href={`/api/v1/submissions/${pathId(submission.id)}/files/${pathId(e.file.id)}/download`}
                            >
                              下载提交时快照：{e.file.title}
                            </a>
                          ) : "run_id" in e ? (
                            <a
                              href={`#event-${e.run_id}-${e.event_seq}`}
                              onClick={
                                onViewEvent
                                  ? (event) => {
                                      event.preventDefault();
                                      onViewEvent(e.run_id, e.event_seq);
                                    }
                                  : undefined
                              }
                            >
                              查看运行事件 #{e.event_seq}
                            </a>
                          ) : "activity" in e ? (
                            e.activity.kind === "memory" ? (
                              <MemorySummary state={e.activity.state} />
                            ) : e.activity.kind === "planning" ? (
                              <PlanningSummary state={e.activity.state} />
                            ) : (
                              <WorkshopSummary
                                activity={e.activity}
                                submissionId={submission.id}
                              />
                            )
                          ) : "answers" in e ? (
                            <AnswersSummary answers={e.answers} />
                          ) : (
                            <span>
                              {e.check === "no_write_on_denial"
                                ? "拒绝后文件保持不变"
                                : "文件与保存记录一致"}{" "}
                              · {e.passed ? "通过" : "未通过"}
                            </span>
                          ))}
                      </div>
                    );
                  })}
                </details>
              )}
            </div>
          </div>
        ))}
    </div>
  );
}
export function SubmissionPanel({
  attempt,
  lesson,
  history,
  runs,
  events,
  incompleteHistory,
  disabled,
  onSubmit,
  onView,
  onRefresh,
  assessmentProfile,
  onFocusTask,
  workshop,
  onWorkshopIssue,
  memoryActivity,
  memoryReload,
  onMemoryActivityChange,
}: {
  attempt: Attempt;
  lesson: Lesson;
  history: Schema["SubmissionSummary"][];
  runs: Run[];
  events: Record<string, Event[]>;
  incompleteHistory: number[];
  disabled: boolean;
  onSubmit: (
    answers: Schema["Answers"],
    options?: AssessmentSubmission,
  ) => Promise<void>;
  onView: (id: string) => Promise<void>;
  onRefresh?: () => Promise<void>;
  assessmentProfile?: Profile;
  onFocusTask: () => void;
  workshop: Workshop | null;
  onWorkshopIssue: (value: boolean) => void;
  memoryActivity: Schema["MemoryActivity"] | null;
  memoryReload: number;
  onMemoryActivityChange: (value: Schema["MemoryActivity"] | null) => void;
}) {
  const action = useAction();
  const form = lesson.answer_form;
  const [option, setOption] = useState("");
  const saved = usePracticeDraft(attempt, form.kind, onRefresh);
  const { draft, setDraft } = saved;
  const hasPracticeDraft = [
    "facts",
    "course",
    "artifact",
    "activity_review",
  ].includes(form.kind);
  const waitingForDraft = hasPracticeDraft && !saved.loaded;
  const facts = draft.kind === "facts" ? draft.facts : {};
  const session = draft.kind === "course" ? draft.session_date : "";
  const room = draft.kind === "course" ? draft.room : "";
  const learningReflection = draft.learning_reflection;
  const [planningActivity, setPlanningActivity] = useState<
    Schema["PlanningActivity"] | null
  >(null);
  const updatePlanningActivity = useCallback(
    (value: Schema["PlanningActivity"] | null) => {
      setPlanningActivity((current) =>
        current && value && current.revision > value.revision ? current : value,
      );
    },
    [],
  );
  const memoryLesson = lesson.id === "06-memory";
  const activity =
    workshop ?? (memoryLesson ? memoryActivity : planningActivity);
  function setFacts(value: Schema["FactsDraftData"]["facts"]) {
    setDraft((old) => (old.kind === "facts" ? { ...old, facts: value } : old));
  }
  const [consentIdentity, setConsentIdentity] = useState<string | null>(null);
  const prefix = useId();
  const fieldId = (key: string) => `${prefix}-${key}`;
  const [showValidation, setShowValidation] = useState(false);
  const [focusRequest, setFocusRequest] = useState<{ id: string } | null>(null);
  const modelAssessment = !!lesson.assessment_policy;
  const needsConsent = modelAssessment && attempt.mode === "live";
  const identity = assessmentProfile
    ? [
        assessmentProfile.id,
        assessmentProfile.revision,
        attempt.id,
        attempt.revision,
        activity?.revision,
        runs.at(-1)?.id,
      ].join("/")
    : null;
  const modelReady =
    !!assessmentProfile &&
    assessmentProfile.credential_status === "configured" &&
    assessmentProfile.connection_check.status === "passed";
  const missing: ValidationIssue[] = [];
  function check(key: string, valid: unknown, message: string) {
    if (!valid) missing.push({ id: fieldId(key), message });
  }
  if (form.kind === "choice")
    check("choice", option, "请选择本关理解题的答案。");
  if (form.kind === "facts")
    for (const task of form.tasks) {
      check(
        `date-${task.task_id}`,
        facts[task.task_id]?.due_date,
        `请填写“${task.label}”的截止日期。`,
      );
      check(
        `source-${task.task_id}`,
        facts[task.task_id]?.source_id,
        `请选择“${task.label}”的依据来源。`,
      );
    }
  if (form.kind === "course") {
    check("session", session, "请根据实际查询结果填写课程日期。");
    check("room", room.trim(), "请根据实际查询结果填写教室。");
  }
  if (form.kind === "activity_review") {
    if (workshop) {
      if (!workshop.ready_to_submit)
        missing.push({ id: "workshop", message: workshop.next_step });
    } else
      check(
        "activity",
        memoryLesson
          ? memoryActivity?.ready_to_submit
          : planningActivity?.state.notifications.length,
        memoryLesson
          ? "请先完成记忆练习的三次会话。"
          : "请先完成变更后的计划预演。",
      );
    check(
      "reflection",
      learningReflection.trim(),
      workshop
        ? "请结合实际操作记录，写一句自己的判断。"
        : memoryLesson
          ? "请写一句对记忆变化的判断。"
          : "请写一句对教室变更的判断。",
    );
  }
  if (needsConsent) {
    if (
      form.kind !== "reflection" &&
      form.kind !== "brief_reflection" &&
      form.kind !== "activity_review"
    )
      check(
        "reflection",
        learningReflection.trim(),
        "请用自己的话填写核对说明。",
      );
    check(
      "model",
      modelReady,
      "请先选择已配置 Key、且通过连接检查的验收模型。",
    );
    if (modelReady)
      check(
        "consent",
        identity !== null && consentIdentity === identity,
        "请确认本次模型验收的内容发送范围和费用，并勾选同意。",
      );
  }
  const issues = showValidation ? missing : [];
  const field = (key: string) => validationAttributes(fieldId(key), issues);
  useLayoutEffect(() => {
    if (focusRequest) focusValidationField(focusRequest.id);
  }, [focusRequest]);
  function validateSubmission() {
    setShowValidation(true);
    if (workshop) onWorkshopIssue(!workshop.ready_to_submit);
    if (!missing.length) return true;
    setFocusRequest({ id: missing[0].id });
    return false;
  }
  async function send(answers: Schema["Answers"]) {
    if (!validateSubmission()) return;
    setShowValidation(false);
    const options: AssessmentSubmission = {};
    if (needsConsent && assessmentProfile)
      options.assessment = {
        profile_id: assessmentProfile.id,
        expected_profile_revision: assessmentProfile.revision,
        consent: true,
      };
    if (
      needsConsent &&
      form.kind !== "reflection" &&
      form.kind !== "brief_reflection" &&
      form.kind !== "activity_review"
    )
      options.learning_reflection = learningReflection;
    setConsentIdentity(null);
    await action.act(() => onSubmit(answers, options));
  }
  const showReview =
    form.kind === "reflection" || form.kind === "brief_reflection";
  const titles = {
    brief_reflection: "两轮对话，一句话复盘",
    reflection: "对照两轮尝试，完成复盘验收",
    choice: "核对理解，提交验收",
    facts: "核对事实与来源",
    course: "核对工具与查询结果",
    artifact: "核对授权与保存产物",
    activity_review: workshop
      ? "看记录，写一句判断"
      : memoryLesson
        ? "核对记忆并提交"
        : "核对计划并提交",
  };
  const guidance = {
    brief_reflection: "核对两轮对话，选择结果判断并说明一句依据。",
    reflection: "对照两轮回答，选出能支持你判断的原话。",
    choice: "运行完成只是一步。请核对材料和结果，再提交本次实训的证据与答案。",
    facts: "勾选后还要请助手读取。再对照原文，检查每个日期和来源。",
    course: "展开查询记录，用工具实际返回的内容核对课程编号、日期和教室。",
    artifact:
      "先看拒绝后文件有没有变化。再找到下一次批准对应的写入结果，打开文件核对内容。",
    activity_review: workshop
      ? "系统会带入这次操作的记录，无需抄写编号。请说清你看到了什么、据此作出什么判断。"
      : memoryLesson
        ? "系统会核对批准、会话读取、删除和待办结果。"
        : "系统会核对两版计划和预演结果。",
  };
  return (
    <section className="panel" id="submit">
      <div className="panel-heading">
        <div>
          <div className="eyebrow">CHECK YOUR UNDERSTANDING</div>
          <h2>{titles[form.kind]}</h2>
        </div>
        <span
          className={`badge ${attempt.mode === "demo" ? "demo" : "subtle"}`}
        >
          {attempt.mode === "demo" ? "演示评测" : "正式验收"}
        </span>
      </div>
      <ValidationSummary issues={issues} />
      {form.kind === "activity_review" && (
        <>
          {workshop ? (
            <div className="workshop-recap">
              {workshop.ready_to_submit ? (
                <WorkshopSummary activity={workshop} />
              ) : (
                <p>{workshop.next_step}</p>
              )}
              <a href="#workshop">返回本关操作区 ↑</a>
            </div>
          ) : (
            <div tabIndex={-1} {...field("activity")}>
              {memoryLesson ? (
                <MemoryPanel
                  attemptId={attempt.id}
                  value={memoryActivity}
                  refreshVersion={memoryReload}
                  runState={runs
                    .map((run) => `${run.id}:${run.status}`)
                    .join(",")}
                  disabled={disabled}
                  onChange={onMemoryActivityChange}
                  onFocusTask={onFocusTask}
                />
              ) : (
                <PlanningPanel
                  attemptId={attempt.id}
                  activity={planningActivity}
                  latestCompletedRunId={
                    runs.findLast((run) => run.status === "completed")?.id
                  }
                  disabled={disabled}
                  onChange={updatePlanningActivity}
                  onFocusTask={onFocusTask}
                />
              )}
            </div>
          )}
          <label>
            {form.prompt}
            <textarea
              {...field("reflection")}
              maxLength={1200}
              rows={3}
              disabled={disabled || action.busy || waitingForDraft}
              value={learningReflection}
              onChange={(event) => {
                const value = event.target.value;
                setDraft((old) => ({ ...old, learning_reflection: value }));
              }}
            />
          </label>
        </>
      )}
      {incompleteHistory.length > 0 && (
        <p className="notice warning">
          第 {incompleteHistory.join("、")}{" "}
          轮的历史证据尚未读全。可在对应轮次重试，再核对该轮回答。
        </p>
      )}
      {hasPracticeDraft && (
        <div className="small" aria-live="polite">
          {saved.error ? (
            <div className="notice warning" role="alert">
              {saved.error}
              {saved.dirty && (
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    const url = URL.createObjectURL(
                      new Blob([JSON.stringify(draft, null, 2)], {
                        type: "application/json",
                      }),
                    );
                    const link = document.createElement("a");
                    link.href = url;
                    link.download = `draft-${attempt.id}.json`;
                    link.click();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                  }}
                >
                  下载当前草稿备份
                </button>
              )}
              <button
                className="text-button"
                type="button"
                onClick={() => {
                  if (
                    !saved.dirty ||
                    confirm("重新读取将替换本页修改，继续吗？")
                  )
                    void saved.reload();
                }}
              >
                重新读取服务端草稿
              </button>
            </div>
          ) : (
            <p role="status">
              {!saved.loaded
                ? "正在读取作答草稿…"
                : saved.dirty || saved.saving
                  ? "正在保存作答草稿…"
                  : saved.hasSaved
                    ? "作答草稿已保存"
                    : "填写后会自动保存草稿"}
            </p>
          )}
        </div>
      )}
      {modelAssessment && (
        <div className="notice model-assessment-consent">
          <strong>
            {attempt.mode === "demo"
              ? "演示只检查操作证据，不计正式通过"
              : "正式通关要看两项，实际操作和你的解释"}
          </strong>
          <details>
            <summary>查看本版本模型验收标准</summary>
            <ul>
              {lesson.assessment_policy!.criteria.map((criterion) => (
                <li key={criterion.id}>
                  <strong>{criterion.title}</strong>：{criterion.description}
                </li>
              ))}
            </ul>
          </details>
          {needsConsent && (
            <>
              <p className="small">
                提交后先核对操作记录。记录符合要求时，才额外调用一次模型。
                {workshop?.kind === "harness"
                  ? "服务商会收到本版设计、A 和 B 的栏目内容、任务、回答、保存记录、文件和你的解释。不会附上整段定位原文或其他个人任务。"
                  : "服务商会收到相关课程资料、任务、回答、工具记录、产物和你的解释。"}
                重新提交可能再次收费。调用失败会保留记录，不会自动重试。
              </p>
              <p className="small" tabIndex={-1} {...field("model")}>
                验收模型：
                {assessmentProfile
                  ? `${assessmentProfile.name} · ${assessmentProfile.model} · ${assessmentProfile.base_url}`
                  : "请先选择已通过连接检查的模型"}
                {!modelReady && (
                  <a
                    href={`/settings?returnTo=${encodeURIComponent(`/practice/${attempt.id}`)}`}
                  >
                    前往模型设置
                  </a>
                )}
              </p>
              {form.kind !== "reflection" &&
                form.kind !== "brief_reflection" &&
                form.kind !== "activity_review" && (
                  <label>
                    我的核对说明
                    <textarea
                      {...field("reflection")}
                      maxLength={6000}
                      rows={3}
                      disabled={disabled || action.busy || waitingForDraft}
                      value={learningReflection}
                      onChange={(event) => {
                        const value = event.target.value;
                        setDraft((old) => ({
                          ...old,
                          learning_reflection: value,
                        }));
                      }}
                      placeholder="你核对了哪些具体依据？回答或产物与原文、工具结果怎样对应？有哪些问题，如何处理？"
                    />
                  </label>
                )}
              <label className="check-label">
                <input
                  {...field("consent")}
                  type="checkbox"
                  checked={identity !== null && consentIdentity === identity}
                  disabled={!modelReady || disabled || action.busy}
                  onChange={(event) =>
                    setConsentIdentity(event.target.checked ? identity : null)
                  }
                />
                我同意发送上述内容，并接受本次模型验收可能产生的费用。
              </label>
            </>
          )}
        </div>
      )}
      {form.kind === "brief_reflection" ? (
        <BriefReview
          incompleteHistory={incompleteHistory.length > 0}
          attempt={attempt}
          runs={runs}
          events={events}
          disabled={disabled || action.busy}
          form={form}
          onValidateSubmission={validateSubmission}
          onRefresh={onRefresh}
          onSubmit={send}
        />
      ) : form.kind === "reflection" ? (
        <ConversationReview
          attempt={attempt}
          runs={runs}
          events={events}
          disabled={disabled || action.busy}
          form={form}
          modelAssessed={modelAssessment}
          onValidateSubmission={validateSubmission}
          onRefresh={onRefresh}
          onSubmit={async (answers) => {
            await send(answers);
          }}
        />
      ) : (
        <p className="small muted">{guidance[form.kind]}</p>
      )}
      <ErrorBox error={action.error} />
      {!!action.error && needsConsent && (
        <p className="small muted">
          若请求结果不明确，请先查看历史提交，避免重复调用。确认需要重新验收后，可刷新、重新勾选同意并主动提交；新请求可能再次计费。
        </p>
      )}
      {!showReview && (
        <>
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              let answers: Schema["Answers"] = {};
              if (form.kind === "activity_review" && activity)
                answers = {
                  kind: "activity_review",
                  activity_revision: activity.revision,
                  explanation: learningReflection.trim(),
                };
              if (form.kind === "choice")
                answers = { question_id: form.question_id, option_id: option };
              if (form.kind === "facts")
                answers = {
                  facts: form.tasks.map((t) => ({
                    task_id: t.task_id,
                    due_date: facts[t.task_id]?.due_date ?? "",
                    source_id: facts[t.task_id]?.source_id ?? "",
                  })),
                };
              if (form.kind === "course")
                answers = {
                  course_id: form.course_id,
                  session_date: session,
                  room,
                };
              void send(answers);
            }}
          >
            <fieldset disabled={disabled || action.busy || waitingForDraft}>
              <legend className="sr-only">本关作答</legend>
              {form.kind === "choice" && (
                <>
                  <p>
                    <strong>{form.prompt}</strong>
                  </p>
                  <div tabIndex={-1} {...field("choice")}>
                    {form.options.map((o) => (
                      <label className="option" key={o.id}>
                        <input
                          required
                          type="radio"
                          name="understanding"
                          value={o.id}
                          checked={option === o.id}
                          onChange={() => setOption(o.id)}
                        />
                        {o.label}
                      </label>
                    ))}
                  </div>
                </>
              )}
              {form.kind === "facts" &&
                form.tasks.map((t) => (
                  <div className="fact-row" key={t.task_id}>
                    <strong>{t.label}</strong>
                    <label>
                      截止日期
                      <input
                        {...field(`date-${t.task_id}`)}
                        type="date"
                        required
                        value={facts[t.task_id]?.due_date ?? ""}
                        onChange={(e) =>
                          setFacts({
                            ...facts,
                            [t.task_id]: {
                              due_date: e.target.value,
                              source_id: facts[t.task_id]?.source_id ?? "",
                            },
                          })
                        }
                      />
                    </label>
                    <label>
                      依据来源
                      <select
                        {...field(`source-${t.task_id}`)}
                        required
                        value={facts[t.task_id]?.source_id ?? ""}
                        onChange={(e) =>
                          setFacts({
                            ...facts,
                            [t.task_id]: {
                              due_date: facts[t.task_id]?.due_date ?? "",
                              source_id: e.target.value,
                            },
                          })
                        }
                      >
                        <option value="">请根据原文选择</option>
                        {form.sources.map((s) => (
                          <option key={s.source_id} value={s.source_id}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>
                ))}
              {form.kind === "course" && (
                <>
                  <p>{form.prompt}</p>
                  <div className="form-grid">
                    <label>
                      课程日期
                      <input
                        {...field("session")}
                        required
                        type="date"
                        value={session}
                        onChange={(e) => {
                          const value = e.target.value;
                          setDraft((old) =>
                            old.kind === "course"
                              ? { ...old, session_date: value }
                              : old,
                          );
                        }}
                      />
                    </label>
                    <label>
                      教室
                      <input
                        {...field("room")}
                        required
                        maxLength={120}
                        value={room}
                        onChange={(e) => {
                          const value = e.target.value;
                          setDraft((old) =>
                            old.kind === "course"
                              ? { ...old, room: value }
                              : old,
                          );
                        }}
                        placeholder="根据查询结果填写"
                      />
                    </label>
                  </div>
                </>
              )}
              {form.kind === "artifact" && (
                <p>{form.prompt} 提交时会冻结当前产物和操作记录。</p>
              )}
              <button className="button" disabled={disabled || action.busy}>
                {action.busy ? "正在验收…" : "提交验收"}
              </button>
            </fieldset>
          </form>
          {disabled && (
            <p className="small muted">
              当前实训运行未结束，或已经重新开始。运行结束后才可提交。
            </p>
          )}
        </>
      )}
      <details className="history">
        <summary>历史提交（{history.length}）</summary>
        {!history.length && <p className="muted small">尚无提交。</p>}
        {history.map((s) => (
          <button
            key={s.id}
            disabled={action.busy}
            className="history-item"
            onClick={() => void action.act(() => onView(s.id))}
          >
            <span>{dateTime(s.created_at)}</span>
            <span>
              {s.passed
                ? "正式通过"
                : s.mode === "demo"
                  ? s.evaluation_passed
                    ? "演示检查通过"
                    : "演示未通过"
                  : "待完善"}{" "}
              →
            </span>
          </button>
        ))}
      </details>
    </section>
  );
}
