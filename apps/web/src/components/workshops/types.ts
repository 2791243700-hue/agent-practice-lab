import type { Schema } from "@/lib/types";

export type Workshop = Exclude<
  Schema["AttemptActivity"],
  { kind: "planning" | "memory" }
>;
export type WorkshopAction = Exclude<
  Schema["AttemptActivityAction"],
  Schema["PlanningActionRequest"] | Schema["MemoryActionRequest"]
>["action"];
export type Act = (action: WorkshopAction) => Promise<boolean>;
export type LabProps<T extends Workshop> = {
  activity: T;
  act: Act;
  disabled: boolean;
};
export const isWorkshop = (lessonId: string) =>
  [
    "07-connectors",
    "08-retrieval",
    "09-collaboration",
    "10-scheduling",
    "11-engineering",
  ].includes(lessonId);

export const names: Record<Workshop["kind"], string> = {
  connectors: "练习日历",
  retrieval: "检索与原文核对",
  collaboration: "通知交接记录",
  scheduling: "定时投递演练",
  harness: "我的简易 Harness",
};

export const shanghaiTime = (iso: string) =>
  new Date(iso).toLocaleString("zh-CN", {
    timeZone: "Asia/Shanghai",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });

export const labels = {
  A: "输入 A",
  B: "输入 B",
  personal: "个人任务",
} as const;

export function promptHint(workshop: Workshop) {
  switch (workshop.kind) {
    case "connectors":
      return "想查哪场活动？需要从练习日历里确认哪些信息？";
    case "retrieval":
      return workshop.state.verified_id
        ? "还想查哪项访客规定？找不到依据时应该怎么做？"
        : "想知道提前多久预约？请它查手册，并给出原文出处。";
    case "collaboration":
      return "通知写给谁？怎样核对更正来源？修订时要保留哪些信息？";
    case "scheduling":
      return "想把本周待办整理成什么样的周报？哪些信息要保留？";
    case "harness":
      return "告诉助手如何按你的设计整理当前输入，保留哪些原值，何时请求保存。";
  }
}
