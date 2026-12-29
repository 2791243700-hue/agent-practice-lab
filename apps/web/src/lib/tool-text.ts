import type { Schema } from "./types";
import { shanghaiTime } from "@/components/workshops/types";

const tasks: Record<string, string> = {
  "submit-summary": "提交课程总结",
  "reserve-lab": "预约实验室",
};
const sources: Record<string, string> = { "notice-week": "课程通知" };
export function taskName(id: string) {
  return Object.hasOwn(tasks, id) ? tasks[id] : id;
}
export function sourceName(id: string) {
  return Object.hasOwn(sources, id) ? sources[id] : id;
}

export function describeCall(call: Schema["ToolCall"]): string {
  switch (call.name) {
    case "list_materials":
      return "查看这次允许读取的材料。";
    case "read_material":
      return "打开材料「" + sourceName(call.arguments.file_id) + "」。";
    case "lookup_course":
      return "用课程编号 " + call.arguments.course_id + " 查询上课安排。";
    case "save_todos":
      return (
        "申请把 " + call.arguments.items.length + " 项待办写入实训工作区。"
      );
    case "remember_preference":
      return "申请记住以后的待办排序方式。";
    case "arrange_memory_todos":
      return "按本次会话的要求排列待办。";
    case "propose_plan":
      return "记录建议的执行顺序，等你预演。";
    case "query_calendar":
      return "只读查询练习日历中的课程汇报。";
    case "search_passages":
      return "在已选材料里查找「" + call.arguments.query + "」。";
    case "answer_with_sources":
      return (
        "记录" +
        (call.arguments.question === "visitors" ? "访客人数" : "预约期限") +
        "的结论和依据。"
      );
    case "save_harness_output":
      return "按这版设计请求写入 " + call.arguments.rows.length + " 栏内容。";
  }
}

export function describeResult(result: Schema["ToolResult"]): string {
  if (result.status !== "ok") return result.data.message;
  switch (result.name) {
    case "list_materials":
      return (
        result.data.materials.map((m) => m.title).join("、") ||
        "这一轮没有选中材料。"
      );
    case "read_material":
      return (
        result.data.content +
        (result.data.truncated ? "\n这里只展示了部分内容。" : "")
      );
    case "lookup_course":
      return [
        result.data.course_id,
        result.data.session_date,
        result.data.room,
      ].join(" · ");
    case "save_todos":
      return (
        result.data.files.map((file) => file.title).join("、") +
        "。请到左侧打开文件核对。"
      );
    case "remember_preference":
      return "已记录长期偏好。下个新会话会按截止日期从早到晚排序。";
    case "arrange_memory_todos":
      return result.data.rows
        .map((row) => row.title + " · " + row.due_date)
        .join("\n");
    case "propose_plan":
      return (
        result.data.steps
          .map(
            (step) =>
              ({
                "find-time": "查共同空档",
                "reserve-room": "预约 " + step.target,
                "notify-group": "通知组员前往 " + step.target,
              })[step.id],
          )
          .join(" → ") + "。这里只记录了计划。"
      );
    case "query_calendar":
      return [
        result.data.event.title,
        shanghaiTime(result.data.event.starts_at) + "（上海时间）",
        result.data.event.room,
      ].join(" · ");
    case "search_passages":
      return (
        result.data.passages
          .map((item) => item.title + " " + item.section + "\n" + item.text)
          .join("\n\n") || "没有找到相关段落。建议换个关键词，或检查材料选择。"
      );
    case "answer_with_sources":
      return result.data.conclusion === "insufficient"
        ? "依据不足。" + result.data.follow_up
        : result.data.amount +
            " " +
            {
              working_days: "个工作日",
              days: "天",
              people: "人",
              unknown: "单位待核对",
            }[result.data.unit] +
            " · " +
            result.data.passages
              .map((item) => item.title + " " + item.section)
              .join("、");
    case "save_harness_output":
      return (
        "第 " +
        result.data.version +
        " 版 · " +
        result.data.file.display_path +
        "。请打开实际文件核对。"
      );
  }
}
