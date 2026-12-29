"use client";
import { useRef, useState } from "react";
import {
  ArrowDown,
  CalendarDays,
  BookOpenCheck,
  Clock3,
  MessagesSquare,
  SlidersHorizontal,
  CheckCircle2,
} from "lucide-react";
import { api, ApiError, pathId } from "@/lib/api";
import { ErrorBox } from "../ui";
import {
  CalendarPanel,
  RetrievalPanel,
  CollaborationPanel,
} from "./evidence-panels";
import { SchedulePanel } from "./schedule-panel";
import { HarnessPanel } from "./harness-panel";
import { names, type Workshop, type Act } from "./types";
import styles from "./panels.module.css";

const icons = {
  connectors: CalendarDays,
  retrieval: BookOpenCheck,
  collaboration: MessagesSquare,
  scheduling: Clock3,
  harness: SlidersHorizontal,
};

export function WorkshopPanel({
  attemptId,
  activity,
  disabled,
  busy,
  historical,
  onBusy,
  onChange,
  onRefresh,
  onFocusTask,
  onMaterials,
  materialCount,
  issue,
}: {
  attemptId: string;
  activity: Workshop;
  disabled: boolean;
  busy: boolean;
  historical: boolean;
  onBusy: (value: boolean) => void;
  onChange: (value: Workshop) => void;
  onRefresh: () => Promise<void>;
  onFocusTask: () => void;
  onMaterials: () => void;
  materialCount: number;
  issue: boolean;
}) {
  const [error, setError] = useState<unknown>(null);
  const locked = useRef(false);
  const errorRef = useRef<HTMLDivElement>(null);
  const Icon = icons[activity.kind];
  const act: Act = async (action) => {
    if (disabled || busy || locked.current) return false;
    locked.current = true;
    onBusy(true);
    setError(null);
    try {
      const updated = await api<Workshop>(
        "/attempts/" + pathId(attemptId) + "/activity/actions",
        {
          method: "POST",
          idempotent: true,
          body: { expected_revision: activity.revision, action },
        },
      );
      onChange(updated);
      return true;
    } catch (e) {
      if (e instanceof ApiError && e.detail.code === "REVISION_CONFLICT") {
        try {
          await onRefresh();
        } catch {
          /* Keep the original conflict visible. */
        }
      }
      setError(e);
      requestAnimationFrame(() =>
        errorRef.current?.scrollIntoView({ block: "nearest" }),
      );
      return false;
    } finally {
      locked.current = false;
      onBusy(false);
    }
  };
  const props = { act, disabled: disabled || busy };
  return (
    <section
      id="workshop"
      tabIndex={-1}
      aria-label={names[activity.kind]}
      aria-invalid={issue || undefined}
      className={"panel " + styles.workshop}
    >
      <div className={styles.heading}>
        <span className={styles.symbol}>
          <Icon size={20} aria-hidden />
        </span>
        <h2>{names[activity.kind]}</h2>
        {activity.ready_to_submit && (
          <span className="badge success">
            <CheckCircle2 size={14} />
            操作已核对
          </span>
        )}
      </div>
      {historical ? (
        <p className={styles.guide}>这是重置前的记录，只能查看。</p>
      ) : (
        <div className={styles.guide} role="status">
          <span>{activity.next_step}</span>
          {activity.ready_to_submit && (
            <a href="#submit">
              去复盘 <ArrowDown size={14} />
            </a>
          )}
        </div>
      )}
      {activity.kind === "connectors" && (
        <CalendarPanel activity={activity} {...props} />
      )}
      {activity.kind === "retrieval" && (
        <RetrievalPanel
          activity={activity}
          {...props}
          onMaterials={onMaterials}
          materialCount={materialCount}
        />
      )}
      {activity.kind === "collaboration" && (
        <CollaborationPanel activity={activity} {...props} />
      )}
      {activity.kind === "scheduling" && (
        <SchedulePanel activity={activity} {...props} />
      )}
      {activity.kind === "harness" && (
        <HarnessPanel attemptId={attemptId} activity={activity} {...props} />
      )}
      <div ref={errorRef}>
        <ErrorBox
          error={error}
          retry={() => {
            setError(null);
            void onRefresh().catch(setError);
          }}
        />
      </div>
      <div className={styles.foot}>
        <div aria-live="polite">
          {busy ? "正在更新练习记录…" : activity.notice}
        </div>
        {!historical && activity.can_run && (
          <button
            type="button"
            disabled={busy || disabled}
            className="text-button"
            onClick={onFocusTask}
          >
            去写任务 <ArrowDown size={14} />
          </button>
        )}
      </div>
    </section>
  );
}
