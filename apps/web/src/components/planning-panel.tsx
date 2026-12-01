"use client";
import { useEffect, useState } from "react";
import { api, pathId } from "@/lib/api";
import type { Schema } from "@/lib/types";
import { ErrorBox, useAction } from "./ui";

type Activity = Schema["PlanningActivity"];
const labels = {
  "find-time": "查共同空档",
  "reserve-room": "预约教室",
  "notify-group": "通知组员",
};

export function PlanningSummary({ state }: { state: Activity["state"] }) {
  return (
    <>
      <p>
        {state.room_unavailable
          ? "A301 已不可用，B204 可用。"
          : "原定教室 A301。"}
      </p>
      {(
        [
          ["初版计划", state.original],
          ["变更后计划", state.revised],
        ] as const
      ).map(([title, plan]) =>
        plan ? (
          <div key={title}>
            <h4>{title}</h4>
            <ol>
              {plan.steps.map(({ id, target }) => (
                <li key={id}>
                  {labels[id]}
                  {target !== "shared-slot" ? `（${target}）` : ""}
                </li>
              ))}
            </ol>
          </div>
        ) : null,
      )}
      <p>
        已预演：
        {state.completed_steps.map((id) => labels[id]).join("、") || "暂无"}
      </p>
      {state.shared_slot && <p>共同空档：{state.shared_slot}</p>}
      {state.notifications.map((room) => (
        <p key={room}>已在练习中通知组员前往 {room}。</p>
      ))}
    </>
  );
}

export function PlanningPanel({
  attemptId,
  runState,
  disabled,
  onChange,
  onFocusTask,
}: {
  attemptId: string;
  runState: string;
  disabled: boolean;
  onChange: (value: Activity | null) => void;
  onFocusTask: () => void;
}) {
  const endpoint = `/attempts/${pathId(attemptId)}/activity`;
  const [activity, setActivity] = useState<Activity | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [loadError, setLoadError] = useState<unknown>(null);
  const action = useAction();
  useEffect(() => {
    let active = true;
    void api<Activity>(endpoint)
      .then((value) => {
        if (!active) return;
        setActivity(value);
        onChange(value);
        setLoadError(null);
      })
      .catch((error) => {
        if (!active) return;
        setLoadError(error);
        onChange(null);
      });
    return () => {
      active = false;
    };
  }, [endpoint, runState, refresh, onChange]);

  async function advance(
    kind: Schema["PlanningActionRequest"]["action"]["kind"],
  ) {
    if (!activity) return;
    try {
      await action.act(async () => {
        const next = await api<Activity>(`${endpoint}/actions`, {
          method: "POST",
          idempotent: true,
          body: { expected_revision: activity.revision, action: { kind } },
        });
        setActivity(next);
        onChange(next);
      });
    } finally {
      setRefresh((old) => old + 1);
    }
  }

  const state = activity?.state;
  const completed = state?.completed_steps.length ?? 0;
  const reveal = completed === 1 && !state?.room_unavailable;
  const ready = state?.room_unavailable ? state.revised : state?.original;
  return (
    <section aria-label="计划预演" className="practice-inset">
      <h3>计划预演</h3>
      <ErrorBox
        error={loadError}
        retry={async () => setRefresh((old) => old + 1)}
      />
      <ErrorBox error={action.error} />
      {state && (
        <>
          <PlanningSummary state={state} />
          {!ready && (
            <p>
              {state.room_unavailable
                ? "发起新一轮，让 Agent 保留已查空档并调整预约和通知。"
                : "请在上方让 Agent 给出汇报计划。"}
            </p>
          )}
          {state.room_unavailable && !ready && !disabled && (
            <button
              type="button"
              className="button secondary"
              onClick={onFocusTask}
            >
              返回任务输入
            </button>
          )}
          {completed < 3 && (reveal || ready) && (
            <button
              type="button"
              className="button secondary"
              disabled={disabled || action.busy || !!loadError}
              onClick={() =>
                void advance(reveal ? "reveal_room_change" : "advance_plan")
              }
            >
              {reveal
                ? "查看教室变更"
                : ["预演查共同空档", "预演预约教室", "预演通知组员"][completed]}
            </button>
          )}
        </>
      )}
    </section>
  );
}
