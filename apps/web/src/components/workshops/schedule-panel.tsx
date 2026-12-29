"use client";
import { useState } from "react";
import { Inbox, History, Clock3, RotateCcw } from "lucide-react";
import type { Schema } from "@/lib/types";
import { Markdown } from "../ui";
import { shanghaiTime, type LabProps } from "./types";
import styles from "./panels.module.css";

const scenarios = {
  temporary: "必做 · 首次临时失败",
  persistent: "选做 · 连续三次失败",
  permanent: "选做 · 永久错误",
  receipt_lost: "选做 · 写入后回执丢失",
};
const statuses = {
  pending: "等待首次投递",
  retry_wait: "等待自动重试",
  delivered: "已确认送达",
  stopped: "已停止",
  needs_review: "结果待核对",
};
type Scenario = keyof typeof scenarios;
function AttemptLog({ row }: { row: Schema["Occurrence"] }) {
  return (
    <ol className={styles.timeline}>
      {row.log.map((log, index) => (
        <li key={index} data-result={log.result}>
          <time dateTime={log.at}>
            {shanghaiTime(log.at).split(" ").at(-1)}
          </time>
          <span>{log.message}</span>
        </li>
      ))}
    </ol>
  );
}

export function SchedulePanel({
  activity,
  act,
  disabled,
}: LabProps<Schema["SchedulingActivity"]>) {
  const { draft, clock, schedule, occurrences, inbox } = activity.state;
  const [fault, setFault] = useState<Scenario>("temporary");
  const [end, setEnd] = useState(false);
  const current = occurrences.at(-1);
  const mustReplay = schedule?.fault === "temporary" && current?.replays === 0;
  const mail = inbox.find((m) => m.occurrence_id === current?.id);
  return (
    <>
      <div className={styles.row}>
        <span className={styles.inline}>
          <Clock3 size={16} />
          上海时间 · 每周一 08:00
        </span>
        <span className={styles.inline}>
          <Inbox size={16} />
          本次实训的练习收件箱
        </span>
      </div>
      {activity.state.can_restore && (
        <div className={styles.row}>
          <span>上次必做已完成。可以结束当前演练，直接回去复盘。</span>
          <button
            className="button secondary"
            disabled={disabled}
            onClick={() => void act({ kind: "restore_schedule" })}
          >
            返回已完成的必做
          </button>
        </div>
      )}
      {!schedule ? (
        draft ? (
          <div className={styles.result}>
            <strong>投递前，核对正文</strong>
            <Markdown text={draft.content} />
            {draft.valid && (
              <>
                <label>
                  演练情景
                  <select
                    disabled={disabled}
                    value={fault}
                    onChange={(e) => setFault(e.target.value as Scenario)}
                  >
                    {Object.entries(scenarios).map(([key, label]) => (
                      <option key={key} value={key}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <p>
                  从 12 月 7 日 07:59
                  开始。只有手动推进练习时钟，才会投递这段固定内容。不会发送真实邮件。
                </p>
                <button
                  className="button"
                  disabled={disabled}
                  onClick={() =>
                    void act({
                      kind: "arm_schedule",
                      run_id: draft.run_id,
                      confirm: true,
                      fault,
                    })
                  }
                >
                  确认正文并授权模拟投递
                </button>
              </>
            )}
          </div>
        ) : (
          <p className="small muted">
            先生成周报并核对内容。每次只要拨动练习时钟，无需真实等待。
          </p>
        )
      ) : (
        <>
          <div className={styles.meters} aria-live="polite">
            <div>
              <span>练习时钟</span>
              <strong>{shanghaiTime(clock)}</strong>
            </div>
            <div>
              <span>本期尝试</span>
              <strong>{current?.tries ?? 0} 次</strong>
            </div>
            <div>
              <span>本期收件</span>
              <strong>{mail ? 1 : 0} 封</strong>
            </div>
          </div>
          <div className={styles.row}>
            <span>{scenarios[schedule.fault]}</span>
            <b>
              第 {occurrences.length || 1} 期 ·{" "}
              {current ? statuses[current.status] : "尚未到投递时间"}
            </b>
          </div>
          {current && <AttemptLog row={current} />}
          <div className="button-row">
            {(!current || current.status === "retry_wait") && (
              <button
                disabled={disabled}
                className="button"
                onClick={() => void act({ kind: "advance_clock" })}
              >
                推进到{" "}
                {current?.next_retry
                  ? shanghaiTime(current.next_retry).split(" ").at(-1)
                  : "08:00"}
              </button>
            )}
            {current?.status === "delivered" && (
              <>
                <button
                  disabled={disabled}
                  className={mustReplay ? "button" : "button secondary"}
                  onClick={() => void act({ kind: "replay_occurrence" })}
                >
                  <RotateCcw size={15} />
                  重放同一期
                </button>
                {!mustReplay && occurrences.length < 12 && (
                  <button
                    disabled={disabled}
                    className="text-button"
                    onClick={() => void act({ kind: "advance_clock" })}
                  >
                    推进到下周一
                  </button>
                )}
              </>
            )}
            {(current?.status === "stopped" ||
              current?.status === "needs_review") && (
              <button
                disabled={disabled}
                className="button"
                onClick={() =>
                  void act({ kind: "resume_delivery", confirmed: true })
                }
              >
                {current.status === "stopped"
                  ? "已确认故障排除，恢复投递"
                  : "先查收件箱，核对回执"}
              </button>
            )}
          </div>
          {inbox.length > 0 && (
            <details className={styles.optional}>
              <summary>
                <Inbox size={15} /> 打开练习收件箱（共 {inbox.length} 封）
              </summary>
              {[...inbox].reverse().map((m) => (
                <article className={styles.result} key={m.occurrence_id}>
                  <strong>
                    第{" "}
                    {occurrences.findIndex((o) => o.id === m.occurrence_id) + 1}{" "}
                    期 · {shanghaiTime(m.delivered_at)} 收到
                  </strong>
                  <Markdown text={m.content} />
                </article>
              ))}
            </details>
          )}
          {occurrences.length > 1 && (
            <details className={styles.optional}>
              <summary>
                <History size={15} /> 回看往期投递
              </summary>
              {occurrences.slice(0, -1).map((row, i) => (
                <div key={row.id}>
                  <strong>
                    第 {i + 1} 期 · {shanghaiTime(row.scheduled_at_utc)}
                  </strong>
                  <AttemptLog row={row} />
                </div>
              ))}
            </details>
          )}
          <details className={styles.optional}>
            <summary>查看已确认正文或更换情景</summary>
            <Markdown text={schedule.content} />
            <p>
              更换情景后将停止当前投递。做完的必做演练和已提交的记录都会保留。
            </p>
            {end ? (
              <div className="button-row">
                <button
                  disabled={disabled}
                  className="button secondary"
                  onClick={() =>
                    void act({ kind: "disarm_schedule" }).then((ok) => {
                      if (ok) setEnd(false);
                    })
                  }
                >
                  确认结束本次演练
                </button>
                <button className="text-button" onClick={() => setEnd(false)}>
                  取消
                </button>
              </div>
            ) : (
              <button
                className="text-button"
                disabled={disabled}
                onClick={() => setEnd(true)}
              >
                结束并更换情景
              </button>
            )}
          </details>
        </>
      )}
    </>
  );
}
