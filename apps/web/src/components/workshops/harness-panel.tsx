"use client";
import { useState } from "react";
import {
  FolderOpen,
  CheckCircle2,
  Download,
  FileCheck2,
  RotateCcw,
} from "lucide-react";
import { api, pathId } from "@/lib/api";
import type { Schema } from "@/lib/types";
import { useAction, Markdown, ErrorBox } from "../ui";
import {
  checks,
  DesignSummary,
  DesignEditor,
  DesignLine,
  type Design,
} from "./harness-design";
import { labels, shanghaiTime, type LabProps, type Act } from "./types";
import styles from "./panels.module.css";

type Case = Schema["HarnessCase"];
type CaseProps = { config: Design; act: Act; disabled: boolean };
type Version = Schema["HarnessState"];
function placeholders(source: Design["source"], label: Case["case"]) {
  if (source === "notice")
    return label === "A"
      ? ["例如，提交读书报告", "例如，周四 17 时"]
      : ["例如，提交实验记录", "例如，周五中午"];
  if (source === "notes")
    return label === "A"
      ? ["例如，制作海报", "例如，小林"]
      : ["例如，检查音响", "例如，小夏"];
  return [];
}

function Inputs({
  config,
  act,
  disabled,
  label,
  existing,
  instance = false,
  onClose,
}: CaseProps & {
  label: Case["case"];
  existing?: Case;
  instance?: boolean;
  onClose?: () => void;
}) {
  const [values, setValues] = useState(
    existing?.values ?? config.fields.map(() => ""),
  );
  const [original, setOriginal] = useState(existing?.source_text ?? "");
  const locate = config.extras?.locate && !existing?.missing.length;
  const hints = placeholders(config.source, label);
  const supplement = existing?.paused;
  const editing = existing && !supplement;
  const needsGap = label === "B" && !existing;
  const [issue, setIssue] = useState("");
  return (
    <form
      aria-label={labels[label] + "材料"}
      className={styles.inputs}
      onSubmit={(e) => {
        e.preventDefault();
        setIssue("");
        if (!values.some((v) => v.trim())) {
          setIssue("请填入这份材料已经提供的信息。");
          return;
        }
        if (
          needsGap &&
          !config.fields.some((f, i) => f.required && !values[i].trim())
        ) {
          setIssue("请留空至少一项必填信息，看看助手会不会先问你。");
          return;
        }
        if (locate) {
          const bad = values.findIndex(
            (v) => v.trim() && !original.includes(v.trim()),
          );
          if (bad >= 0) {
            setIssue(
              "原文里找不到“" +
                config.fields[bad].label +
                "”的内容。请照录对应的原文。",
            );
            return;
          }
        }
        const extra = locate ? { source_text: original } : {};
        void act(
          existing
            ? supplement
              ? { kind: "supplement_input", values }
              : { kind: "revise_input", values, ...extra }
            : instance
              ? { kind: "instance_input", values, ...extra }
              : { kind: "prepare_input", case: label, values, ...extra },
        ).then((ok) => {
          if (ok) onClose?.();
        });
      }}
    >
      <h3>
        {labels[label]} ·{" "}
        {supplement
          ? "补齐缺失信息"
          : editing
            ? "修正本次材料"
            : label === "A"
              ? "完整材料"
              : label === "B"
                ? "换一件事，故意留一项空白"
                : instance
                  ? "交给本机实例试用"
                  : "换新材料再用一次"}
      </h3>
      <p className={styles.hint}>
        {supplement
          ? "只需补上空白项，先前的原文仍会保留。"
          : needsGap
            ? config.fields.filter((f) => f.required).length === 1
              ? "只有一个必填栏。这次先留空它，在可选栏填一条与 A 不同的新信息。"
              : "这次换一份新材料，填入已有信息，故意留空一项必填内容。看看助手会不会先等你补充。"
            : "可用虚构的材料练习。不要填写密钥或个人隐私。每栏最多 250 字。"}
      </p>
      {locate && (
        <label>
          本次原文
          <textarea
            required
            maxLength={3000}
            rows={3}
            value={original}
            disabled={disabled}
            onChange={(e) => setOriginal(e.target.value)}
            placeholder="粘贴这一次的材料，再把要保留的内容逐栏照录。"
          />
          <small>
            本机查找每一栏首次出现的行号。模型只收到你填写的栏目，不会收到整段原文。
          </small>
        </label>
      )}
      <div className={styles.columns}>
        {config.fields.map((f, i) => {
          const locked =
            existing &&
            existing.missing.length > 0 &&
            !existing.missing.includes(i);
          return (
            <label key={i}>
              {f.label} {f.required ? "（必填）" : "（可选）"}
              <DesignLine
                aria-label={labels[label] + " · " + f.label}
                required={
                  f.required &&
                  !needsGap &&
                  (label !== "personal" || !!existing)
                }
                readOnly={!!locked}
                disabled={disabled}
                value={values[i]}
                maxLength={250}
                placeholder={
                  needsGap &&
                  f.required &&
                  i === config.fields.findLastIndex((field) => field.required)
                    ? "这项可以先留空"
                    : (hints[i] ?? "按你的材料填写")
                }
                onChange={(e) =>
                  setValues(
                    values.map((v, n) => (n === i ? e.target.value : v)),
                  )
                }
              />
            </label>
          );
        })}
      </div>
      {issue && (
        <p className="danger-text" role="alert">
          {issue}
        </p>
      )}
      <div className="button-row">
        <button disabled={disabled} className="button">
          {supplement
            ? "确认补充并继续"
            : editing
              ? "确认修正"
              : label === "A"
                ? "检查输入 A"
                : label === "B"
                  ? "检查输入 B"
                  : instance
                    ? "让本机实例检查"
                    : "检查新材料"}
        </button>
        {onClose && (
          <button type="button" className="text-button" onClick={onClose}>
            取消
          </button>
        )}
        <small>先检查材料，不会调用模型。</small>
      </div>
    </form>
  );
}

function Source({ item }: { item: Case }) {
  if (!item.source_text) return null;
  return (
    <details>
      <summary>对照本次原文与行号</summary>
      <ol className={styles.source}>
        {item.source_text.split(/\r\n?|\n/).map((line, i) => (
          <li key={i} data-used={item.source_lines?.includes(i + 1)}>
            {line || " "}
          </li>
        ))}
      </ol>
    </details>
  );
}

function Output({
  attemptId,
  item,
  config,
  act,
  disabled,
}: CaseProps & { attemptId: string; item: Case }) {
  const action = useAction();
  const [content, setContent] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const receipt = item.receipt!;
  const file =
    "/attempts/" + pathId(attemptId) + "/files/" + pathId(receipt.file.id);
  return (
    <div className={styles.output}>
      <div className={styles.row}>
        <span className={styles.inline}>
          <FileCheck2 size={16} />
          {labels[item.case]} · 工具已写入
        </span>
        <button
          type="button"
          className="text-button"
          disabled={action.busy}
          onClick={() =>
            void action.act(async () => {
              setContent("");
              setMismatch(false);
              const preview = await api<Schema["FilePreview"]>(file);
              if (
                preview.file.sha256 !== receipt.file.sha256 ||
                preview.content !== receipt.preview ||
                preview.truncated
              ) {
                setMismatch(true);
                return;
              }
              setContent(preview.content);
            })
          }
        >
          <FolderOpen size={15} />
          打开{labels[item.case]} 的文件
        </button>
      </div>
      <ErrorBox error={action.error} />
      {mismatch && (
        <p role="alert" className="danger-text">
          这份文件与批准时的预览不一致，暂时无法确认。请检查本地文件，再重新打开。
        </p>
      )}
      {content && (
        <>
          <Markdown text={content} />
          <div className="button-row">
            {!item.checked && (
              <button
                className="button"
                disabled={disabled || action.busy}
                onClick={() =>
                  void act({ kind: "check_output", case: item.case })
                }
              >
                已{checks[config.check]}
              </button>
            )}
            <a href={"/api/v1" + file + "/download"}>
              <Download size={15} /> 下载本次文件
            </a>
          </div>
        </>
      )}
    </div>
  );
}

function Compare({ state, attemptId }: { state: Version; attemptId: string }) {
  return (
    <div className={styles.columns}>
      {state.cases
        .filter((c) => c.case !== "personal")
        .map((c) => (
          <div key={c.id} className={styles.result}>
            <div className={styles.row}>
              <strong>
                {labels[c.case]} · 第 {c.version} 版
              </strong>
              {c.checked && (
                <span className="success-text">
                  <CheckCircle2 size={14} /> 已读回
                </span>
              )}
            </div>
            <dl>
              {state.config?.fields.map((f, i) => (
                <div key={i}>
                  <dt>{f.label}</dt>
                  <dd>
                    {c.initial[i] || "未填写"}
                    {c.source_lines?.[i] && (
                      <small> · 原文第 {c.source_lines[i]} 行</small>
                    )}
                    {c.supplemented && c.missing.includes(i) && (
                      <strong> → 本人补充 {c.values[i]}</strong>
                    )}
                  </dd>
                </div>
              ))}
            </dl>
            <small>
              {c.missing.length
                ? "缺项时暂停，未写入" +
                  (c.supplemented ? "。补齐后恢复。" : "")
                : "材料齐全，无需暂停。"}
            </small>
            <Source item={c} />
            {c.reviewed && <p className="success-text">生成前已复核输入</p>}
            {c.receipt && (
              <details>
                <summary>单独批准 · 查看写入回执</summary>
                <p>{c.receipt.file.display_path}</p>
                <Markdown text={c.receipt.preview} />
                <a
                  href={
                    "/api/v1/attempts/" +
                    pathId(attemptId) +
                    "/files/" +
                    pathId(c.receipt.file.id) +
                    "/download"
                  }
                >
                  下载{labels[c.case]} 文件
                </a>
              </details>
            )}
          </div>
        ))}
    </div>
  );
}

function Deployment({
  state,
  disabled,
  act,
}: {
  state: Version;
  disabled: boolean;
  act: Act;
}) {
  const release = state.instance;
  return (
    <details className={styles.optional}>
      <summary>选做 · 在本机独立试用、重启或回滚</summary>
      <p>
        在本机启动一个只接受本课程操作的小程序，用保存的设计检查新材料。实例只在本机可用，模型请求和写入仍由你在本页面确认。关闭实训服务后实例会停止。
      </p>
      <div className="button-row">
        <button
          className="button secondary"
          disabled={disabled}
          onClick={() =>
            void act({ kind: "deploy_release", version: state.version! })
          }
        >
          发布第 {state.version} 版到本机
        </button>
        {release && (
          <>
            <button
              className="text-button"
              disabled={disabled}
              onClick={() => void act({ kind: "restart_instance" })}
            >
              重启并读回
            </button>
            {release.status !== "stopped" && (
              <>
                <button
                  className="text-button"
                  disabled={disabled}
                  onClick={() => void act({ kind: "probe_instance" })}
                >
                  检查实例
                </button>
                <button
                  className="text-button"
                  disabled={disabled}
                  onClick={() => void act({ kind: "stop_instance" })}
                >
                  停止实例
                </button>
              </>
            )}
          </>
        )}
      </div>
      {release && (
        <p role="status">
          第 {release.version} 版 ·{" "}
          {release.status === "running" && release.verified
            ? "本机实例检查通过"
            : release.status === "stopped"
              ? "已停止"
              : "请检查实例和文件"}{" "}
          · 重启 {release.restarts} 次
          {release.artifact &&
            release.verified &&
            " · 已读回 " + release.artifact}
        </p>
      )}
      <p className={styles.hint}>
        要回滚，在上方重新打开之前保存的版本，再点发布。完成这版 A、B
        后，可把下一份“个人任务”交给实例检查。
      </p>
    </details>
  );
}

export function HarnessPanel({
  attemptId,
  activity,
  act,
  disabled,
}: LabProps<Schema["HarnessActivity"]> & { attemptId: string }) {
  const state = activity.state;
  const { config, version, reopened, versions } = state;
  const [editing, setEditing] = useState(false);
  const [change, setChange] = useState(false);
  const [reuse, setReuse] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  const current = state.cases.find((item) => item.case === state.current_case);
  const a = state.cases.find((item) => item.case === "A");
  const b = state.cases.find((item) => item.case === "B");
  const ready = activity.ready_to_submit;
  const viaInstance =
    state.instance?.version === version &&
    state.instance?.status === "running" &&
    state.instance.verified;
  const props = { disabled, act };
  const reset = () => {
    setEditing(false);
    setChange(false);
    setReuse(false);
    setSelected(null);
  };
  if (!config || editing)
    return <DesignEditor {...props} saved={config} onClose={reset} />;
  return (
    <>
      <div className={styles.progress}>
        {["保存设计", "核对 A", "重新打开", "核对 B"].map((label, i) => (
          <span
            key={i}
            data-done={Boolean([config, a?.checked, reopened, b?.checked][i])}
          >
            <b>
              {[config, a?.checked, reopened, b?.checked][i] ? (
                <CheckCircle2 size={14} />
              ) : (
                i + 1
              )}
            </b>
            {label}
          </span>
        ))}
      </div>
      <div className={styles.row}>
        <strong>
          {config.name} · 第 {version} 版
        </strong>
        <button
          type="button"
          disabled={disabled}
          className="text-button"
          onClick={() => setEditing(true)}
        >
          修改并另存一版
        </button>
      </div>
      <details className={styles.optional}>
        <summary>查看这版规则和核对标准</summary>
        <DesignSummary config={config} />
        <a
          download={"harness-v" + version + ".json"}
          href={
            "data:application/json;charset=utf-8," +
            encodeURIComponent(JSON.stringify(config, null, 2))
          }
        >
          下载本版设计（不含输入和批准）
        </a>
      </details>
      {versions.length > 1 && (
        <div className={styles.row}>
          <label>
            历史版本
            <select
              value={selected ?? version!}
              disabled={disabled}
              onChange={(e) => setSelected(Number(e.target.value))}
            >
              {versions.map((v) => (
                <option key={v.version} value={v.version}>
                  第 {v.version} 版 · {v.name}
                </option>
              ))}
            </select>
          </label>
          <button
            className="button secondary"
            disabled={disabled}
            onClick={() =>
              void act({
                kind: "reopen_harness",
                version: selected ?? version!,
              }).then((ok) => {
                if (ok) reset();
              })
            }
          >
            打开所选版本
          </button>
        </div>
      )}
      <Compare state={state} attemptId={attemptId} />
      {!a && (
        <Inputs key={"A" + version} label="A" config={config} {...props} />
      )}
      {a?.checked && !reopened && (
        <button
          className="button"
          disabled={disabled}
          onClick={() =>
            void act({ kind: "reopen_harness", version: version! })
          }
        >
          <RotateCcw size={15} />
          重新打开这一版
        </button>
      )}
      {reopened && !b && (
        <Inputs key={"B" + version} label="B" config={config} {...props} />
      )}
      {current && (current.paused || change) && (
        <Inputs
          key={current.id}
          label={current.case}
          existing={current}
          config={config}
          {...props}
          onClose={change ? () => setChange(false) : undefined}
        />
      )}
      {current && current.blocked && (
        <button
          className="button secondary"
          disabled={disabled}
          onClick={() => void act({ kind: "acknowledge_failure" })}
        >
          已检查文件，允许重新尝试
        </button>
      )}
      {current &&
        !current.receipt &&
        !current.paused &&
        !current.blocked &&
        !change && (
          <>
            {current.case === "personal" && (
              <>
                <p>本次材料 · {current.values.filter(Boolean).join(" · ")}</p>
                <Source item={current} />
              </>
            )}
            {config.extras?.review && !current.reviewed && (
              <div className={styles.review}>
                <strong>
                  复核{labels[current.case]} · 这次只会整理以下内容
                </strong>
                <dl>
                  {config.fields.map((field, index) => (
                    <div key={index}>
                      <dt>{field.output}</dt>
                      <dd>{current.values[index] || "跳过空白项"}</dd>
                    </div>
                  ))}
                </dl>
                <button
                  disabled={disabled}
                  className="button"
                  onClick={() => void act({ kind: "review_input" })}
                >
                  我已核对本次输入
                </button>
              </div>
            )}
            <button
              disabled={disabled}
              className="text-button"
              onClick={() => setChange(true)}
            >
              修正本次{current.missing.length ? "补充" : "输入"}
            </button>
          </>
        )}
      {current?.receipt &&
        (!current.checked || current.case === "personal") && (
          <Output
            key={current.id}
            item={current}
            config={config}
            attemptId={attemptId}
            {...props}
          />
        )}
      {ready && (
        <>
          {state.next_review_at && (
            <p className={styles.inline}>
              复用提醒 · {shanghaiTime(state.next_review_at)}（上海时间） ·
              可以在学习记录中找到这版设计。
            </p>
          )}
          {reuse ? (
            <Inputs
              key={"personal" + version}
              label="personal"
              instance={viaInstance}
              config={config}
              {...props}
              onClose={() => setReuse(false)}
            />
          ) : (
            <button
              className="button secondary"
              type="button"
              disabled={disabled}
              onClick={() => setReuse(true)}
            >
              换新材料再用一次{viaInstance ? "（本机实例）" : ""}
            </button>
          )}
        </>
      )}
      <Deployment state={state} disabled={disabled} act={act} />
    </>
  );
}
