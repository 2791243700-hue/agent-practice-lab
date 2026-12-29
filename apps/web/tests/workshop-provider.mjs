// The scripted model receives the same OpenAI-compatible request as an external
// provider. Keep this fixture entirely inside the Playwright test server.
export function workshopMessage({ messages, tools = [] }) {
  const allowed = new Set(tools.map((t) => t.function.name));
  const system = messages
    .filter((m) => m.role === "system")
    .flatMap((m) =>
      Array.isArray(m.content)
        ? m.content.map((block) => block.text)
        : [m.content],
    )
    .join("\n");
  const question = JSON.stringify(messages.filter((m) => m.role === "user"));
  const results = messages.filter((m) => m.role === "tool");
  const answer = (content) => ({ role: "assistant", content });
  function call(name, args) {
    return {
      role: "assistant",
      content: null,
      tool_calls: [
        {
          id: "browser-" + name + "-" + results.length,
          type: "function",
          function: { name, arguments: JSON.stringify(args) },
        },
      ],
    };
  }
  if (allowed.has("query_calendar")) {
    return results.length
      ? answer("根据本轮回执，课程汇报在研讨室 302。")
      : call("query_calendar", { event_id: "course-report" });
  }
  if (allowed.has("search_passages")) {
    const visit = question.includes("访客");
    if (!results.length)
      return call("search_passages", {
        query: visit ? "访客登记" : "实验室预约提前期限",
      });
    if (results.length === 1)
      return call("answer_with_sources", {
        question: visit ? "visitors" : "booking",
        conclusion: visit ? "insufficient" : "specified",
        amount: visit ? null : 2,
        unit: visit ? "unknown" : "working_days",
        passage_ids: [visit ? "handbook-current-3" : "handbook-current-2"],
        follow_up: visit ? "请向实验室管理员确认访客人数限制。" : "",
      });
    return answer(
      visit
        ? "访客人数没有依据，请向实验室管理员确认。"
        : "现行手册规定至少提前 2 个工作日。",
    );
  }
  if (allowed.has("save_harness_output")) {
    if (results.length) return answer("请核对工具返回的写入记录。");
    const line = system
      .split("\n")
      .find(
        (line) => line.startsWith("{") && line.includes("输出栏目及对应原值"),
      );
    return line
      ? call("save_harness_output", {
          rows: JSON.parse(line)["输出栏目及对应原值"],
        })
      : answer("未收到配置。");
  }
  if (system.includes("你是起草员。只看基础通知"))
    return answer("请组员周五 15:00 到 A301 参加汇报。");
  if (system.includes("你是复核员。"))
    return answer("依据更正单，请将 A301 改到 B204。");
  if (system.includes("依据复核员有来源的意见"))
    return answer(
      question.includes("故意未改")
        ? "周五 15:00 请到 A301。"
        : "周五 15:00 请到 B204 参加汇报。",
    );
  if (system.includes("本周待办："))
    return answer("本周任务\n- 周三提交读书报告。\n- 周五参加小组汇报。");
  return null;
}
