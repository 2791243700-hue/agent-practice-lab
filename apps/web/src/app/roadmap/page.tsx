"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowUpRight, Download } from "lucide-react";
import { ErrorBox, Heading, useAction } from "@/components/ui";
import { api, pathId } from "@/lib/api";
import type { Schema } from "@/lib/types";
import styles from "./roadmap.module.css";

const stages = [
  {
    title: "说清任务，核对结果",
    goals: [
      {
        id: "01-task",
        title: "定义任务",
        goal: "比较两轮回答，把有用的要求写成下次也能用的验收标准。",
      },
      {
        id: "02-context",
        title: "提供材料",
        goal: "对照原文核实日期和来源，找出还需要问清楚的信息。",
      },
      {
        id: "03-tools",
        title: "使用工具",
        goal: "查看查询参数和实际返回，确认 Agent 确实查到了所需信息。",
      },
      {
        id: "04-permission",
        title: "管理权限",
        goal: "先拒绝一次保存，再核对并批准新请求，打开文件确认写入结果。",
      },
    ],
  },
  {
    title: "让流程适应变化",
    goals: [
      {
        id: "05-planning",
        title: "调整计划",
        goal: "教室临时变更时，保留已查好的空档，重新安排预约和通知。",
      },
      {
        id: "06-memory",
        title: "管理记忆",
        goal: "区分长期偏好与本次要求，换个会话验证记忆是否生效、能否删除。",
      },
      {
        id: "07-connectors",
        title: "连接服务",
        goal: "只允许 Agent 读取练习日历，用一次实际查询验证连接。",
      },
      {
        id: "08-retrieval",
        title: "检索依据",
        goal: "从新旧手册中找到生效的条款，缺少依据时明确说出哪里无法确定。",
      },
    ],
  },
  {
    title: "检查、恢复，再用到自己的任务里",
    goals: [
      {
        id: "09-collaboration",
        title: "分工复核",
        goal: "让两个角色分别起草和复核，追踪有依据的更正是否进入终稿。",
      },
      {
        id: "10-scheduling",
        title: "定时与恢复",
        goal: "用模拟时钟观察失败和重试，检查收件箱，确认同一期只送达一次。",
      },
      {
        id: "11-engineering",
        title: "设计自用的简易 Harness",
        goal: "选一件常做的事，定好权限和停止条件。用同一套规则处理两份材料，验证信息不全时能暂停，补齐后能继续。",
      },
    ],
  },
];

export default function Roadmap() {
  const [published, setPublished] = useState<Set<string> | null>(null);
  const action = useAction();
  function loadCatalog() {
    void action.act(async () => {
      const { items } = await api<Schema["LessonList"]>("/lessons");
      setPublished(new Set(items.map((lesson) => lesson.id)));
    });
  }
  useEffect(loadCatalog, []);

  return (
    <>
      <Link className="back-link" href="/">
        <ArrowLeft size={15} /> 全部课程
      </Link>
      <Heading
        eyebrow="十一关学习路线"
        title="为自己设计一个简易 Harness"
        description="每次换一份材料，仍能按同一套规则做事。你来决定 Agent 能用什么工具、何时停下来问你、怎样检查结果。这套安排就是你的 Harness。"
      />
      <ErrorBox error={action.error} retry={loadCatalog} />
      <div className={styles.layout}>
        <div className={styles.route}>
          {stages.map((stage) => (
            <section key={stage.title}>
              <h2>{stage.title}</h2>
              <ol>
                {stage.goals.map(({ id, title, goal }) => (
                  <li key={id}>
                    <span className={styles.number}>{id.slice(0, 2)}</span>
                    <div>
                      <div className={styles.row}>
                        <h3>{title}</h3>
                        {published &&
                          (published.has(id) ? (
                            <Link
                              href={`/lessons/${pathId(id)}`}
                              aria-label={`阅读「${title}」导读`}
                            >
                              看导读
                              <ArrowUpRight size={14} aria-hidden="true" />
                            </Link>
                          ) : (
                            <span>规划中</span>
                          ))}
                      </div>
                      <p>{goal}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
        <aside className={styles.example} aria-labelledby="example-title">
          <span>毕业作品示例</span>
          <h2 id="example-title">我的通知整理助手</h2>
          <p>
            每周我都会收到新的课程通知。每次整理一件事，下面的规则可以反复用。
          </p>
          <dl>
            <dt>只读我这次提供的材料</dt>
            <dd>列出事项和截止时间，注明每一栏的出处。</dd>
            <dt>缺信息就停下来</dt>
            <dd>没写截止时间，先问我。把我补充的信息单独标出来。</dd>
            <dt>我批准后再保存</dt>
            <dd>
              先给我看草稿。我拒绝就停止，批准后等写入成功，再打开文件核对。
            </dd>
          </dl>
          <h3>换两份通知试一试</h3>
          <p>第一份写着“5 月 8 日 17 时前交报告”，核对清单上的截止时间。</p>
          <p>再换成“请交实验记录”。这次它应该问你哪天交，等你补齐后再继续。</p>
          <a className="button" href="/harness-design.md" download>
            <Download size={16} aria-hidden="true" /> 下载空白设计单
          </a>
          <small>用记事本填写即可，供自己练习，不计入通关进度。</small>
          {published?.has("11-engineering") && (
            <p>
              <Link href="/lessons/11-engineering">
                去第十一关试做这个助手 →
              </Link>
            </p>
          )}
        </aside>
      </div>
    </>
  );
}
