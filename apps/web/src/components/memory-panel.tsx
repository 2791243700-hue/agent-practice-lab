"use client";

import { useEffect, useRef, useState } from "react";
import { api, pathId } from "@/lib/api";
import type { Schema } from "@/lib/types";
import { ErrorBox, useAction } from "./ui";

type Activity = Schema["MemoryActivity"];

export function MemorySummary({ state }: { state: Activity["state"] }) {
  return (
    <>
      <p>
        当前是第 {state.session} 次会话。
        {state.preference
          ? "已保存偏好：待办按截止日期由早到晚排序。"
          : state.saved_run_id
            ? "长期偏好已删除。"
            : "尚未保存长期偏好。"}
      </p>
      {(
        [
          ["第一次会话的结果", state.initial],
          ["新会话的结果", state.recalled],
          ["删除后的会话结果", state.forgotten],
        ] as const
      ).map(([title, result]) =>
        result ? (
          <section key={title} aria-label={title}>
            <h4>{title}</h4>
            <p>
              {result.preference_run_id
                ? "本轮读取了已批准的长期排序偏好。"
                : "本轮没有读取长期偏好。"}
              {result.layout === "table" ? " 使用表格。" : " 使用列表。"}
            </p>
            {result.layout === "table" ? (
              <div className="table-scroll">
                <table aria-label={title}>
                  <thead>
                    <tr>
                      <th>事项</th>
                      <th>截止日期</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.rows.map((row) => (
                      <tr key={row.task_id}>
                        <td>{row.title}</td>
                        <td>{row.due_date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <ol>
                {result.rows.map((row) => (
                  <li key={row.task_id}>
                    {row.title} · {row.due_date}
                  </li>
                ))}
              </ol>
            )}
          </section>
        ) : null,
      )}
    </>
  );
}

export function MemoryPanel({
  attemptId,
  value,
  refreshVersion,
  runState,
  disabled,
  onChange,
  onFocusTask,
}: {
  attemptId: string;
  value: Activity | null;
  refreshVersion: number;
  runState: string;
  disabled: boolean;
  onChange: (value: Activity | null) => void;
  onFocusTask: () => void;
}) {
  const endpoint = `/attempts/${pathId(attemptId)}/activity`;
  const readVersion = useRef(0);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [reload, setReload] = useState(0);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const action = useAction();
  useEffect(() => {
    let active = true;
    const read = ++readVersion.current;
    void api<Activity>(endpoint)
      .then((current) => {
        if (!active || read !== readVersion.current) return;
        onChange(current);
        setLoadError(null);
      })
      .catch((error) => {
        if (!active || read !== readVersion.current) return;
        setLoadError(error);
        onChange(null);
      });
    return () => {
      active = false;
    };
  }, [endpoint, onChange, refreshVersion, reload, runState]);

  function attemptAction(
    kind: Schema["MemoryActionRequest"]["action"]["kind"],
  ) {
    if (!value) return;
    void action.act(async () => {
      readVersion.current += 1;
      onChange(null);
      try {
        const next = await api<Activity>(`${endpoint}/actions`, {
          method: "POST",
          idempotent: true,
          body: { expected_revision: value.revision, action: { kind } },
        });
        onChange(next);
        setConfirmDelete(false);
        if (kind === "start_session") onFocusTask();
      } catch (error) {
        setReload((current) => current + 1);
        throw error;
      }
    });
  }

  const working = disabled || action.busy || !!loadError;
  const state = value?.state;
  return (
    <section
      id="memory-practice"
      aria-label="记忆练习"
      className="practice-inset"
    >
      <h3>记忆练习</h3>
      <ErrorBox
        error={loadError}
        retry={async () => setReload((current) => current + 1)}
      />
      <ErrorBox error={action.error} />
      {value && state && (
        <>
          <MemorySummary state={state} />
          {state.session === 1 && !value.can_start_session && (
            <p>
              在第一次会话说明长期要求和仅本次有效的要求。核对授权与表格结果后再开启新会话。
            </p>
          )}
          {state.session === 2 && state.preference && !value.can_forget && (
            <p>
              在新会话中只请 Agent 整理三项待办，再核对顺序、排版和偏好来源。
            </p>
          )}
          {state.session === 3 && !value.ready_to_submit && (
            <p>再次请 Agent 整理三项待办，并核对本轮读取记录。</p>
          )}
          {value.can_start_session && (
            <button
              type="button"
              className="button secondary"
              disabled={working}
              onClick={() => attemptAction("start_session")}
            >
              开启新会话
            </button>
          )}
          {value.can_forget &&
            (confirmDelete ? (
              <div role="group" aria-label="确认删除长期偏好">
                <p>
                  删除后，新会话将读取不到这条偏好。你仍可回看本次练习的历史结果。
                </p>
                <div className="button-row">
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => setConfirmDelete(false)}
                  >
                    取消
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    disabled={working}
                    onClick={() => attemptAction("forget_preference")}
                  >
                    确认删除偏好
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                className="button secondary"
                disabled={working}
                onClick={() => setConfirmDelete(true)}
              >
                删除排序偏好
              </button>
            ))}
        </>
      )}
    </section>
  );
}
