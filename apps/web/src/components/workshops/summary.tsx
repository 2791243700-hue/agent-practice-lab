import { pathId } from "@/lib/api";
import type { Schema } from "@/lib/types";
import { labels, shanghaiTime, type Workshop } from "./types";

export function answerText(a: Schema["SourceAnswer"]) {
  if (a.conclusion === "insufficient") return "依据不足。" + a.follow_up;
  const units = {
    working_days: "个工作日",
    days: "天",
    people: "人",
    unknown: "（单位待核对）",
  };
  return (
    (a.question === "booking" ? "提前 " : "访客 ") +
    a.amount +
    " " +
    units[a.unit]
  );
}

export function WorkshopSummary({
  activity,
  submissionId,
}: {
  activity: Workshop;
  submissionId?: string;
}) {
  const expand = Boolean(submissionId);
  switch (activity.kind) {
    case "connectors": {
      const receipt = activity.state.receipt;
      return receipt ? (
        <p>
          只读查询 · {receipt.event.title} ·{" "}
          {shanghaiTime(receipt.event.starts_at)} · {receipt.event.room}
        </p>
      ) : (
        <p>还没有日历回执。</p>
      );
    }
    case "retrieval":
      return (
        <>
          {[activity.state.booking, activity.state.visitors].map(
            (a) =>
              a && (
                <p key={a.question}>
                  {a.question === "booking" ? "预约期限" : "访客人数"} ·{" "}
                  {answerText(a)}
                  {a.passages.map((p) => (
                    <span key={p.passage_id}>
                      　{p.title} {p.section}
                      {expand && " · " + p.text}
                    </span>
                  ))}
                </p>
              ),
          )}
        </>
      );
    case "collaboration":
      return (
        <ol className="workshop-brief">
          {activity.state.stages.map((s, i) => (
            <li key={s.id}>
              {["初稿", "复核", "修订"][i]} · {s.text}
            </li>
          ))}
        </ol>
      );
    case "scheduling": {
      const first = activity.state.occurrences[0];
      return first ? (
        <>
          <p>
            第 1 期 · 共尝试 {first.tries} 次，重放 {first.replays} 次，收件箱{" "}
            {
              activity.state.inbox.filter(
                (mail) => mail.occurrence_id === first.id,
              ).length
            }{" "}
            封。
          </p>
          {expand && (
            <ul>
              {first.log.map((e, i) => (
                <li key={i}>
                  {shanghaiTime(e.at)} · {e.message}
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p>等待第一次投递。</p>
      );
    }
    case "harness":
      return !activity.state.config ? (
        <p>还没有保存设计。</p>
      ) : (
        <div>
          <p>
            {activity.state.config?.name} · 第 {activity.state.version} 版
          </p>
          {activity.state.cases
            .filter((c) => c.case !== "personal")
            .map((c) => (
              <div key={c.id}>
                <strong>
                  {labels[c.case]} ·{" "}
                  {c.supplemented ? "缺项暂停后补齐" : "首次输入"}
                </strong>
                <p>
                  {c.values
                    .map(
                      (value, i) =>
                        value &&
                        (activity.state.config?.fields[i]?.label ?? "栏目") +
                          "：" +
                          value +
                          (c.missing.includes(i) ? "（本人补充）" : ""),
                    )
                    .filter(Boolean)
                    .join(" · ")}{" "}
                  {c.checked
                    ? "（已读回核对）"
                    : c.paused
                      ? "（还缺必填项）"
                      : "（等待核对）"}
                </p>
                {submissionId && c.receipt && (
                  <a
                    href={
                      "/api/v1/submissions/" +
                      pathId(submissionId) +
                      "/files/" +
                      pathId(c.receipt.file.id) +
                      "/download"
                    }
                  >
                    下载提交时的{labels[c.case]} 文件
                  </a>
                )}
              </div>
            ))}
        </div>
      );
  }
}
