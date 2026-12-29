"""Declarative design checks and rendering shared by preview, write, readback and grading."""

import re
from datetime import datetime, timedelta, timezone

from agent_school.activities.workshop import require


def normalize_config(config):
    for key in ("name", "purpose"):
        config[key] = config[key].strip()
        require(len(config[key]) >= 2, "请给设计起名，并用一句话说明它要整理什么。")
    fields = config["fields"]
    for key in ("label", "output"):
        for field in fields:
            field[key] = field[key].strip()
        names = {f[key].casefold() for f in fields if f[key]}
        require(len(names) == len(fields), "输入栏和输出栏都要有名字，同一侧的名称不能重复。")
    require(any(f["required"] for f in fields), "至少设一项必填，才能验证缺项时会暂停。")
    extras = config.get("extras")
    if extras:
        if extras["reminder"] is not None:
            extras["reminder"] = extras["reminder"].strip()
            require(extras["reminder"], "请写下一句每次都要核对的提醒，或关闭这项选择。")
        if not any(extras.values()):
            config.pop("extras")
    return config


def locate_sources(config, values, original=None):
    """Keep the whole original local. The model only needs approved field values."""
    if not config.get("extras", {}).get("locate"):
        require(original is None, "这版设计没有开启原文定位，请只填写栏目。")
        return {"source_text": None, "source_lines": []}
    require(original and original.strip(), "这版设计需要原文。请粘贴本次材料，保留原来的分行。")
    lines = original.splitlines()
    locations = []
    for field, value in zip(config["fields"], values):
        number = next((i for i, line in enumerate(lines, 1) if value and value in line), None)
        require(not value or number, f"在原文中找不到“{field['label']}”这一栏的内容。请从原文照录。")
        locations.append(number)
    return {"source_text": original, "source_lines": locations}


def needs_review(config, case):
    return config.get("extras", {}).get("review", False) and not case.get("reviewed")


def next_monday(current):
    local = datetime.fromisoformat(current).astimezone(timezone(timedelta(hours=8)))
    target = local.replace(hour=8, minute=0, second=0, microsecond=0)
    target += timedelta(days=(-target.weekday()) % 7)
    if target <= local:
        target += timedelta(days=7)
    return target.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def markdown_text(value):
    # User text must stay literal, even after a downloaded artifact is opened elsewhere.
    return re.sub(r"([\\*_\[\]<>~#!`])", r"\\\1", value)


def clean_values(config, values):
    require(len(values) == len(config["fields"]), "栏目数量已改变，请按当前版本重新填入材料。")
    values = [v.strip() for v in values]
    require(any(values), "请先填写这份材料中已有的信息。")
    require(
        not any(v in ("未知", "待补充", "待定", "未提供", "无", "?", "？", "—") for v in values),
        "不知道的值请留空，已有的信息请直接填写。",
    )
    return values


def missing(config, values):
    return [i for i, f in enumerate(config["fields"]) if f["required"] and not values[i]]


def different(a, values):
    return any(v and v.casefold() != prev.casefold() for v, prev in zip(values, a["values"]))


def rows_for(config, case):
    return [{"label": f["output"], "value": v} for f, v in zip(config["fields"], case["values"]) if v]


def render(config, case):
    title = "个人任务" if case["case"] == "personal" else "输入 " + case["case"]
    lines = [f"# {markdown_text(config['name'])} · {title}", "", "设计第 " + str(case["version"]) + " 版", ""]
    table = config["format"] == "table"
    if table:
        lines += ["| 栏目 | 内容 | 依据 |", "| --- | --- | --- |"]
    for i, (field, value) in enumerate(zip(config["fields"], case["values"])):
        if not value:
            continue
        source = "本人补充" if i in case["missing"] else "本次材料"
        if case.get("source_lines") and case["source_lines"][i]:
            source = f"原文第 {case['source_lines'][i]} 行"
        source += " · " + markdown_text(field["label"])
        output = markdown_text(field["output"])
        value = markdown_text(value)
        if table:
            lines.append(f"| {output} | {value} | {source} |")
        else:
            lines.append(f"- {output}：{value}（{source}）")
    reminder = config.get("extras", {}).get("reminder")
    if reminder:
        lines += ["", "核对提醒 · " + markdown_text(reminder)]
    return "\n".join(lines) + "\n"


def preview(state, case):
    label = case["case"]
    return {
        "case": label,
        "version": state["version"],
        "destination": f"harness-v{state['version']}-{label}-{case['id'][-8:]}.md",
        "preview": render(state["config"], case),
    }
