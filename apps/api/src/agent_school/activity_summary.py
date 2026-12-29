"""A short human-readable companion to the complete frozen JSON and files."""

from datetime import datetime, timedelta, timezone


def local_time(value):
    # Some Windows Python 3.11 locales cannot encode Chinese strftime literals.
    local = datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=8)))
    return f"{local.month:02d} 月 {local.day:02d} 日 {local.hour:02d}:{local.minute:02d}"


def activity_summary(activity):
    state = activity["state"]
    kind = activity["kind"]
    lines = ["## 导出时的练习进度", ""]
    if kind == "connectors":
        lines.append("连接检查已通过。" if state["checked"] else "当前没有可用的日历连接。")
        for key in ("receipt", "mcp_receipt"):
            receipt = state[key]
            if receipt:
                event = receipt["event"]
                lines.append(
                    f"- {receipt['adapter'].upper()} 实际读到 {event['title']}，{local_time(event['starts_at'])}（上海时间），{event['room']}。"
                )
    elif kind == "retrieval":
        for key, title in (("booking", "预约期限"), ("visitors", "访客人数")):
            answer = state[key]
            if not answer:
                continue
            unit = {"people": "人", "days": "天", "working_days": "个工作日", "unknown": ""}[answer["unit"]]
            text = (
                f"{answer['amount']} {unit}"
                if answer["conclusion"] == "specified"
                else "依据不足。" + answer["follow_up"]
            )
            lines.append(f"- {title} · {text}")
            for passage in answer["passages"]:
                lines.append(f"  - {passage['title']} {passage['section']} · {passage['text']}")
    elif kind == "collaboration":
        lines.append("更正单已提供给复核员。" if state["with_source"] else "本次练习没有提供更正单。")
        for label, stage in zip(("初稿", "复核意见", "修订稿"), state["stages"]):
            lines.extend([f"### {label}", "", stage["text"], ""])
    elif kind == "scheduling":
        lines.append("练习时钟 · " + local_time(state["clock"]) + "（上海时间）。只向本次实训的收件箱投递。")
        for i, item in enumerate(state["occurrences"], 1):
            count = sum(m["occurrence_id"] == item["id"] for m in state["inbox"])
            lines.extend(
                [
                    "",
                    f"### 第 {i} 期 · 尝试 {item['tries']} 次，重放 {item['replays']} 次，收到 {count} 封",
                    "",
                ]
            )
            lines.extend(f"- {local_time(log['at'])} · {log['message']}" for log in item["log"])
    elif kind == "harness" and state["config"]:
        design = state["config"]
        lines.extend(
            [
                f"**{design['name']} · 第 {state['version']} 版**",
                "",
                design["purpose"],
                "",
                "每次只读本次输入，缺项先问，每次写入须单独批准。",
            ]
        )
        for case in state["cases"]:
            label = "个人任务" if case["case"] == "personal" else "输入 " + case["case"]
            status = (
                "缺项暂停，补充后恢复"
                if case["supplemented"]
                else ("等待补充" if case["paused"] else "输入完整")
            )
            lines.extend(["", f"### {label} · {status}", ""])
            for i, field in enumerate(design["fields"]):
                value = case["values"][i] or "未填写"
                source = "本人补充" if case["supplemented"] and i in case["missing"] else "本次材料"
                if case.get("source_lines") and case["source_lines"][i]:
                    source = f"原文第 {case['source_lines'][i]} 行"
                lines.append(f"- {field['label']} → {field['output']} · {value}（{source}）")
            if case["receipt"]:
                info = case["receipt"]["file"]
                filename = info["display_path"].split("/")[-1]
                result = "已读回核对" if case["checked"] else "还没有读回核对"
                lines.extend(
                    ["", f"本次已批准并写入，{result}。[打开这份文件](files/{info['id']}/{filename})"]
                )
        lines.extend(["", "各版本设计与验证记录保存在 harness/versions.json。"])
    if activity["ready_to_submit"]:
        lines.extend(["", "必做操作已完成。是否正式通过请查看提交记录。"])
    else:
        lines.extend(["", activity["next_step"]])
    return lines


def submission_summary(submissions):
    lines = ["## 提交记录", ""]
    if not submissions:
        return [*lines, "尚未提交验收。"]
    for submission in sorted(submissions, key=lambda entry: entry["created_at"]):
        if submission["mode"] == "demo":
            status = "演示检查通过，不计正式成绩" if submission["evaluation_passed"] else "演示仍需补充"
        elif submission["passed"]:
            status = "正式通过"
        elif submission.get("model_assessment", {}).get("status") == "unavailable":
            status = "模型验收未完成"
        else:
            status = "尚未通过"
        lines.extend([f"### {local_time(submission['created_at'])}（上海时间） · {status}", ""])
        explanation = submission["answers"].get("explanation") or submission.get("learning_reflection")
        if explanation:
            lines.extend(["我的判断 · " + explanation, ""])
        lines.extend(f"- {rule['message']}" for rule in submission["rules"])
        lines.append("")
    return lines
