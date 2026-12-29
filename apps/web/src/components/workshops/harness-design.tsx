"use client";
import { useId, useState, type ComponentProps } from "react";
import { ArrowRight, Plus, Trash2 } from "lucide-react";
import type { Schema } from "@/lib/types";
import type { Act } from "./types";
import styles from "./panels.module.css";

export type Design = Schema["HarnessConfig"];
export const checks = {
  sources: "逐栏核对原值与出处",
  order: "核对原值、出处和栏目顺序",
};
export const recoveries = {
  retry_after_check: "提示错误，由我修改后再发送",
  stop_for_review: "暂停，等我确认已检查文件再继续",
};
const template = (
  name: string,
  purpose: string,
  source: Design["source"],
  pairs: [string, string][],
): Design => ({
  name,
  purpose,
  source,
  fields: pairs.map(([label, output]) => ({ label, output, required: true })),
  format: source === "notes" ? "table" : "list",
  check: "sources",
  recovery: "stop_for_review",
  approval: "each_write",
  missing: "ask",
});
const templates = {
  notice: template(
    "我的通知整理助手",
    "把每次课程通知整理成一条有出处的待办。",
    "notice",
    [
      ["事项", "要做什么"],
      ["截止时间", "何时完成"],
    ],
  ),
  notes: template(
    "我的会议分工助手",
    "把一次会议决定整理为可以核对的行动清单。",
    "notes",
    [
      ["决定", "行动"],
      ["负责人", "由谁负责"],
    ],
  ),
  custom: template("", "", "custom", [
    ["", ""],
    ["", ""],
  ]),
};
const sourceNames = {
  notice: "课程通知",
  notes: "会议纪要",
  custom: "自拟材料",
};
const defaults: Schema["HarnessExtras"] = {
  locate: false,
  review: false,
  weekly: false,
  reminder: null,
};
const optionalSteps = [
  [
    "locate",
    "从本次原文定位出处",
    "粘贴原文后，逐栏查找相同内容，文件标出命中的行号。",
  ],
  [
    "review",
    "生成之前由我复核",
    "先检查输入。改了材料或补充信息后，需要重新确认。",
  ],
  [
    "weekly",
    "每周提醒我再用一次",
    "核对完 B 或个人任务后，学习记录会标出下一个周一 08:00（上海时间）。没有系统通知或自动调用。",
  ],
] as const;
export function DesignSummary({ config }: { config: Design }) {
  return (
    <div className={styles.rules}>
      <p>{config.purpose}</p>
      <dl>
        <dt>允许读取</dt>
        <dd>你本次填写的{sourceNames[config.source]}和补充信息</dd>
        <dt>如何整理</dt>
        <dd>
          {config.format === "table" ? "表格" : "清单"} ·{" "}
          {config.fields
            .map(
              (f) =>
                f.label + (f.required ? "（必填）" : "") + " → " + f.output,
            )
            .join("、")}
        </dd>
        <dt>何时停止</dt>
        <dd>必填信息缺失先问你。{recoveries[config.recovery]}。</dd>
        <dt>唯一写入</dt>
        <dd>你逐次批准后，保存到本实训的工作区</dd>
        <dt>如何核对</dt>
        <dd>{checks[config.check]}</dd>
        {config.extras && (
          <>
            <dt>我选的功能</dt>
            <dd>
              {[
                ...optionalSteps
                  .filter(([key]) => config.extras?.[key])
                  .map(([, text]) => text),
                config.extras.reminder &&
                  "固定提醒「" + config.extras.reminder + "」",
              ]
                .filter(Boolean)
                .join("、")}
            </dd>
          </>
        )}
      </dl>
    </div>
  );
}

// A field becomes one Markdown cell. Explain a rejected value at its source.
export function DesignLine({
  value,
  ...input
}: ComponentProps<"input"> & { value: string }) {
  const description = useId();
  const issue = value.includes("|")
    ? "竖线 | 会隔开表格的两栏，请改用逗号或顿号。"
    : value.length > 0 && !value.trim()
      ? "请填写实际内容，或删掉空格。"
      : value &&
          input.minLength &&
          value.trim().length < input.minLength &&
          value.length >= input.minLength
        ? "去掉首尾空格后至少需要两个字。"
        : "";
  return (
    <>
      <input
        {...input}
        value={value}
        aria-invalid={issue ? true : undefined}
        aria-describedby={issue ? description : undefined}
        ref={(node) => {
          node?.setCustomValidity(issue);
        }}
      />
      {issue && (
        <small id={description} className="danger-text" role="alert">
          {issue}
        </small>
      )}
    </>
  );
}

export function DesignEditor({
  saved,
  act,
  disabled,
  onClose,
}: {
  saved: Design | null;
  act: Act;
  disabled: boolean;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState(saved ?? templates.notice);
  const extras = draft.extras ?? defaults;
  function choose(change: Partial<Schema["HarnessExtras"]>) {
    setDraft({ ...draft, extras: { ...extras, ...change } });
  }
  function change(index: number, props: Partial<Schema["HarnessField"]>) {
    setDraft({
      ...draft,
      fields: draft.fields.map((f, i) =>
        i === index ? { ...f, ...props } : f,
      ),
    });
  }
  const duplicates = (key: "label" | "output") =>
    draft.fields.some(
      (item, i) =>
        item[key].trim() &&
        draft.fields
          .slice(0, i)
          .some(
            (prev) =>
              prev[key].trim().toLowerCase() === item[key].trim().toLowerCase(),
          ),
    );
  const duplicate = duplicates("label") || duplicates("output");
  const required = draft.fields.some((f) => f.required);
  return (
    <form
      className={styles.editor}
      aria-label="设计工作规则"
      onSubmit={(e) => {
        e.preventDefault();
        if (!required || duplicate) return;
        void act({ kind: "save_harness", config: draft }).then((ok) => {
          if (ok) onClose();
        });
      }}
    >
      <fieldset disabled={disabled}>
        <legend>1 · 选择一件经常做的事</legend>
        <div className={styles.tabs}>
          {(["notice", "notes", "custom"] as const).map((key) => (
            <button
              type="button"
              key={key}
              aria-pressed={draft.source === key}
              onClick={() => {
                if (key !== draft.source) setDraft(templates[key]);
              }}
            >
              {key === "custom" ? "自己设计" : sourceNames[key]}
            </button>
          ))}
        </div>
        <div className={styles.columns}>
          <label>
            设计名称
            <DesignLine
              required
              minLength={2}
              maxLength={50}
              value={draft.name}
              placeholder="例如，读书笔记整理助手"
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            />
          </label>
          <label>
            每次想得到什么
            <DesignLine
              required
              minLength={2}
              maxLength={180}
              value={draft.purpose}
              placeholder="把一条摘录整理成复习卡片"
              onChange={(e) => setDraft({ ...draft, purpose: e.target.value })}
            />
          </label>
        </div>
      </fieldset>
      <fieldset disabled={disabled}>
        <legend>2 · 哪些信息必须有，结果怎么排</legend>
        <p className={styles.hint}>
          这里只填栏目名称，保存设计后再填具体内容。每次处理一件事。
        </p>
        {draft.fields.map((field, i) => (
          <div key={i} className={styles.fieldRow}>
            <label>
              {i === 0 && "输入栏"}
              <DesignLine
                aria-label={"输入栏 " + (i + 1)}
                required
                maxLength={22}
                value={field.label}
                placeholder={i ? "例如，页码" : "例如，书名"}
                onChange={(e) => change(i, { label: e.target.value })}
              />
            </label>
            <ArrowRight size={14} aria-hidden />
            <label>
              {i === 0 && "输出栏"}
              <DesignLine
                aria-label={"输出栏 " + (i + 1)}
                required
                maxLength={22}
                value={field.output}
                placeholder={i ? "例如，在哪一页" : "例如，出处"}
                onChange={(e) => change(i, { output: e.target.value })}
              />
            </label>
            <label className="check-label">
              <input
                type="checkbox"
                aria-label={"第 " + (i + 1) + " 项必填"}
                checked={field.required}
                onChange={(e) => change(i, { required: e.target.checked })}
              />
              必填
            </label>
            <button
              type="button"
              className="text-button"
              disabled={draft.fields.length <= 2}
              aria-label={"移除第 " + (i + 1) + " 栏"}
              onClick={() =>
                setDraft({
                  ...draft,
                  fields: draft.fields.filter((_, n) => i !== n),
                })
              }
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
        {duplicate && (
          <p role="alert" className="danger-text">
            请给同一侧的栏目起不同的名字。
          </p>
        )}
        {!required && (
          <p role="alert" className="danger-text">
            请至少勾选一项必填，供第二次验证使用。
          </p>
        )}
        <button
          className="text-button"
          type="button"
          disabled={draft.fields.length >= 6}
          onClick={() =>
            setDraft({
              ...draft,
              fields: [
                ...draft.fields,
                { label: "", output: "", required: false },
              ],
            })
          }
        >
          <Plus size={15} />
          添加一栏
        </button>
        <div className={styles.columns}>
          <label>
            产物格式
            <select
              value={draft.format}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  format: e.target.value as Design["format"],
                })
              }
            >
              <option value="list">清单</option>
              <option value="table">表格</option>
            </select>
          </label>
          <label>
            批准前检查
            <select
              value={draft.check}
              onChange={(e) =>
                setDraft({ ...draft, check: e.target.value as Design["check"] })
              }
            >
              {Object.entries(checks).map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
        </div>
      </fieldset>
      <fieldset disabled={disabled}>
        <legend>3 · 什么时候要停下来</legend>
        <p className={styles.hint}>
          只读本次材料，缺项就停下来问你。只允许写入本次实训的工作区，每次保存前都要你批准。不会读取旧聊天、自动投递或调用外部工具。
        </p>
        <label>
          如果检查或写入失败
          <select
            value={draft.recovery}
            onChange={(e) =>
              setDraft({
                ...draft,
                recovery: e.target.value as Design["recovery"],
              })
            }
          >
            {Object.entries(recoveries).map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      <details className={styles.optional}>
        <summary>
          选做 · 为自己的任务加几条规则
          {Object.values(extras).some(Boolean) && "（已选择）"}
        </summary>
        <fieldset disabled={disabled} className={styles.choices}>
          <legend>只选用得上的，全部跳过也能完成</legend>
          {optionalSteps.map(([key, text, explain]) => (
            <label key={key}>
              <input
                type="checkbox"
                checked={extras[key]}
                onChange={(e) => choose({ [key]: e.target.checked })}
              />
              <span>
                {text}
                <small>{explain}</small>
              </span>
            </label>
          ))}
          <label>
            <input
              type="checkbox"
              checked={extras.reminder !== null}
              onChange={(e) =>
                choose({ reminder: e.target.checked ? "" : null })
              }
            />
            <span>
              记住一句固定的核对提醒
              <small>
                只在这版设计的每份文件末尾加上这句话。不要写本次任务的具体答案。
              </small>
            </span>
          </label>
          {extras.reminder !== null && (
            <DesignLine
              aria-label="固定提醒"
              required
              maxLength={80}
              placeholder="例如，发出前再和负责人确认一次"
              value={extras.reminder}
              onChange={(e) => choose({ reminder: e.target.value })}
            />
          )}
        </fieldset>
      </details>
      <div className="button-row">
        <button
          disabled={disabled || !required || duplicate}
          className="button"
        >
          {saved ? "另存为新版本" : "保存设计"}
        </button>
        {saved && (
          <button
            className="text-button"
            disabled={disabled}
            type="button"
            onClick={onClose}
          >
            取消修改
          </button>
        )}
        <small>只保存在本机，不会调用模型。</small>
      </div>
    </form>
  );
}
