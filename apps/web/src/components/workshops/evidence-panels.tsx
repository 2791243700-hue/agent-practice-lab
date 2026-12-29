"use client";
import { ArrowRight, Check, FileSearch, ShieldCheck } from "lucide-react";
import type { Schema } from "@/lib/types";
import { Markdown } from "../ui";
import { answerText } from "./summary";
import { shanghaiTime, type LabProps } from "./types";
import styles from "./panels.module.css";

function CalendarRead({ receipt }: { receipt: Schema["CalendarReceipt"] }) {
  const event = receipt.event;
  return (
    <div className={styles.result}>
      <strong>
        {receipt.adapter === "api" ? "日历 API 回执" : "MCP 回执"} ·{" "}
        {event.title}
      </strong>
      <p>
        {shanghaiTime(event.starts_at)}（上海时间）　{event.room}
      </p>
      <details>
        <summary>查看服务记录</summary>
        <dl>
          <dt>活动</dt>
          <dd>{event.id}</dd>
          <dt>本次授权</dt>
          <dd>{receipt.grant_id}</dd>
          <dt>回执编号</dt>
          <dd>{receipt.receipt_id}</dd>
        </dl>
        <ol>
          {receipt.steps.map((s) => (
            <li key={s}>
              {(
                {
                  initialize: "建立会话",
                  "notifications/initialized": "确认初始化完成",
                  "tools/list": "发现日历查询工具",
                  "tools/call": "调用工具，读取日程",
                } as Record<string, string>
              )[s] ?? "读取指定活动"}{" "}
              · {s}
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

export function CalendarPanel({
  activity,
  act,
  disabled,
}: LabProps<Schema["ConnectorsActivity"]>) {
  const s = activity.state;
  return (
    <>
      <div className={styles.progress}>
        {["只读授权", "检查连接", "查询回执"].map((label, i) => (
          <span
            data-done={Boolean([s.grant_id, s.checked, s.receipt][i])}
            key={label}
          >
            <b>
              {[s.grant_id, s.checked, s.receipt][i] ? (
                <Check size={13} />
              ) : (
                i + 1
              )}
            </b>
            {label}
          </span>
        ))}
      </div>
      <div className={styles.inline}>
        <ShieldCheck size={17} />
        仅本机练习日历 · 可查课程汇报，不能增删日程
      </div>
      <div className="button-row">
        {!s.grant_id ? (
          <>
            <button
              className="button"
              disabled={disabled}
              onClick={() =>
                void act({
                  kind: "connect_calendar",
                  adapter: "api",
                  scope: "read",
                })
              }
            >
              {s.outage ? "重新授权只读" : "允许只读访问"}
            </button>
            <button
              className="button secondary"
              disabled={disabled}
              onClick={() =>
                void act({
                  kind: "connect_calendar",
                  adapter: "api",
                  scope: "deny",
                })
              }
            >
              暂不允许
            </button>
          </>
        ) : (
          <>
            {!s.checked && (
              <button
                className="button"
                disabled={disabled}
                onClick={() => void act({ kind: "check_calendar" })}
              >
                检查连接
              </button>
            )}
            {s.checked && (
              <strong className="success-text">
                连接已通过 · 当前使用 {s.adapter === "api" ? "API" : "MCP"}
              </strong>
            )}
            <button
              className="text-button"
              disabled={disabled}
              onClick={() => void act({ kind: "disconnect_calendar" })}
            >
              断开并收回权限
            </button>
          </>
        )}
      </div>
      <div className={styles.columns}>
        {s.receipt && <CalendarRead receipt={s.receipt} />}
        {s.mcp_receipt && <CalendarRead receipt={s.mcp_receipt} />}
      </div>
      {s.grant_id && (
        <details className={styles.optional}>
          <summary>选做 · {s.receipt ? "试试 MCP 或" : "体验"}连接中断</summary>
          {s.receipt && (
            <>
              <p>
                MCP 会先询问服务有哪些工具，再调用日历查询。切换后，向 Agent
                提出同一个问题，比较两份回执。
              </p>
              <button
                className="button secondary"
                disabled={disabled}
                onClick={() =>
                  void act({
                    kind: s.adapter === "api" ? "try_mcp" : "use_api",
                  })
                }
              >
                {s.adapter === "api" ? "切换到 MCP" : "切回日历 API"}
              </button>
            </>
          )}
          <p>
            模拟中断会使当前授权失效。请重新授权、检查并查询，旧查询仍可在对话里回看。
          </p>
          <button
            disabled={disabled}
            className="text-button"
            onClick={() => void act({ kind: "simulate_outage" })}
          >
            模拟连接中断
          </button>
        </details>
      )}
    </>
  );
}

export function RetrievalPanel({
  activity,
  act,
  disabled,
  materialCount,
  onMaterials,
}: LabProps<Schema["RetrievalActivity"]> & {
  materialCount: number;
  onMaterials: () => void;
}) {
  const s = activity.state;
  return (
    <>
      <div className={styles.row}>
        <span>已选 {materialCount} 份材料 · 每次最多找出 3 段</span>
        <button type="button" className="text-button" onClick={onMaterials}>
          {materialCount ? "查看材料选择" : "去选择材料"}{" "}
          <ArrowRight size={14} />
        </button>
      </div>
      <div className={styles.columns}>
        {(["booking", "visitors"] as const).map((key, i) => {
          const answer = s[key];
          return (
            <div className={styles.result} key={key}>
              <strong>
                {i + 1} ·{" "}
                {i === 0 ? "实验室要提前多久预约？" : "可以带几位访客？"}
              </strong>
              {answer ? (
                <>
                  <p>{answerText(answer)}</p>
                  {answer.passages.map((p) => (
                    <details key={answer.run_id + p.passage_id}>
                      <summary>
                        打开引用 · {p.title} {p.section}
                      </summary>
                      <p className={styles.quote}>{p.text}</p>
                      <details>
                        <summary>查看上下文</summary>
                        <Markdown text={p.context} />
                      </details>
                      {i === 0 &&
                        (s.verified_id === p.passage_id ? (
                          <span className="success-text">已核对原文</span>
                        ) : (
                          <button
                            className="button secondary"
                            disabled={disabled}
                            onClick={() =>
                              void act({
                                kind: "verify_passage",
                                passage_id: p.passage_id,
                              })
                            }
                          >
                            已核对原文
                          </button>
                        ))}
                    </details>
                  ))}
                </>
              ) : (
                <p className="muted">
                  {i === 0
                    ? "等待检索并提供引用"
                    : "核对第一问后，另发一轮询问"}
                </p>
              )}
            </div>
          );
        })}
      </div>
      {s.searches.length > 0 && (
        <details className={styles.optional}>
          <summary>查看最近检索的全部命中段落</summary>
          {s.searches.map((search, i) => (
            <div key={i}>
              <p className={styles.inline}>
                <FileSearch size={16} />
                检索词 · {search.query}
              </p>
              {search.passages.length === 0 && (
                <p>没有匹配段落。试试更具体的关键词或检查材料选择。</p>
              )}
              {search.passages.map((p) => (
                <div key={p.passage_id} className={styles.quote}>
                  <strong>
                    {p.title} · {p.section}
                  </strong>
                  <p>{p.text}</p>
                </div>
              ))}
            </div>
          ))}
        </details>
      )}
    </>
  );
}

export function CollaborationPanel({
  activity,
  act,
  disabled,
}: LabProps<Schema["CollaborationActivity"]>) {
  const s = activity.state;
  return (
    <>
      <ol className={styles.stages}>
        {["起草员 · 初稿", "复核员 · 核对地点", "起草员 · 修订稿"].map(
          (title, i) => {
            const stage = s.stages[i];
            return (
              <li key={title} data-done={Boolean(stage)}>
                <span className={styles.dot}>
                  {stage ? <Check size={13} /> : i + 1}
                </span>
                <div>
                  <strong>{title}</strong>
                  <small>
                    {
                      [
                        "只读基础通知",
                        s.with_source
                          ? "收到初稿与更正单"
                          : "收到初稿，缺少更正单",
                        "收到复核意见与基础通知",
                      ][i]
                    }
                  </small>
                  {stage && <p>{stage.text}</p>}
                </div>
              </li>
            );
          },
        )}
      </ol>
      <details className={styles.optional}>
        <summary>选做 · 如果建议没有出处呢？</summary>
        <p>
          试试复核员拿不到更正单时会发生什么。恢复更正单后，做完的必做记录可以直接找回，无需重复调用。
        </p>
        <button
          disabled={disabled}
          className="button secondary"
          onClick={() =>
            void act({ kind: "set_review_source", with_source: !s.with_source })
          }
        >
          {s.with_source ? "试试没有出处的建议" : "恢复更正单"}
        </button>
      </details>
    </>
  );
}
