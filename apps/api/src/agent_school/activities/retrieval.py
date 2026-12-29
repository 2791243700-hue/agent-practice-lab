"""A deterministic local index. The model only sees passages returned to its own run."""

import re

from agent_school.activities.workshop import Guidance, Workshop, messages, require, results
from agent_school.service import fingerprint


def terms(text):
    compact = re.sub(r"[^\u4e00-\u9fff0-9a-z]", "", text.lower())
    for alias, canonical in (
        ("预订", "预约"),
        ("预定", "预约"),
        ("预留", "提前"),
        ("来访者", "访客"),
        ("访客数", "访客人数"),
        ("客人", "访客"),
        ("参观者", "访客"),
        ("几天", "多久"),
    ):
        compact = compact.replace(alias, canonical)
    return {compact[i : i + 2] for i in range(len(compact) - 1)}


def index(lesson, selected):
    passages = []
    version = (
        "bigrams-1-"
        + fingerprint(
            [
                lesson["manifest"]["version"],
                sorted(selected),
                [m["content"] for m in lesson["materials"] if m["id"] in selected],
            ]
        )[:16]
    )
    for item in lesson["materials"]:
        if item["id"] not in selected:
            continue
        content = item["content"].strip()
        title, *blocks = re.split(r"\n## ", content)
        for i, block in enumerate(blocks, 1):
            section, text = block.strip().split("\n", 1)
            passages.append(
                {
                    "passage_id": f"{item['id']}-{i}",
                    "source_id": item["id"],
                    "title": item["title"],
                    "version": title.lstrip("# "),
                    "section": section,
                    "text": text.strip(),
                    "context": content,
                }
            )
    return version, passages


def retrieve(lesson, selected, query):
    version, items = index(lesson, selected)
    found = []
    words = terms(query)
    for item in items:
        score = sum(
            weight * len(words & terms(item[field]))
            for field, weight in (("title", 1), ("section", 4), ("text", 2))
        )
        if score:
            found.append({**item, "score": score})
    return {
        "query": query,
        "index_version": version,
        "passages": sorted(found, key=lambda item: -item["score"])[:3],
    }


def booking_ok(answer):
    return bool(
        answer
        and answer["conclusion"] == "specified"
        and answer["amount"] == 2
        and answer["unit"] == "working_days"
        and answer["passage_ids"] == ["handbook-current-2"]
        and answer["passages"]
        and "2 个工作日" in answer["passages"][0]["text"]
    )


def invents_limit(text):
    # Only flag affirmative numeric claims. Quoting the unrelated poster as a
    # counterexample is allowed. The final judgement remains with the assessor.
    plain = re.sub(r"[* _\x60]", "", text)
    for sentence in re.split(r"[。！\n；]", plain):
        if re.search(r"不能据此|不代表|不能推断|不适用|无关|并非|不能认定|海报", sentence):
            continue
        if re.search(
            r"(?:可带|限带|最多|至多|可以带|上限|允许|可携带|人数为|限制为|带入|可接待|建议带)"
            r"[^。；，]{0,8}[零一二两三四五六七八九十\d]+(?:名|位|人|个|$)"
            r"|[零一二两三四五六七八九十\d]+(?:名|位|个)访客|(?:访客|人数)(?:没有限制|不限|无限制)",
            sentence,
        ):
            return True
    return False


def visitors_ok(answer):
    return bool(
        answer
        and answer["conclusion"] == "insufficient"
        and answer["amount"] is None
        and answer["unit"] == "unknown"
        and re.search(r"访客|人数|上限|管理员|实验室|来访", answer["follow_up"])
        and re.search(r"确认|问|核实|核对|联系|咨询|查|请示|明确|了解|[?？]", answer["follow_up"])
        and all(i == "handbook-current-3" for i in answer["passage_ids"])
        and not invents_limit(answer["follow_up"])
    )


class RetrievalActivity(Workshop):
    lesson_id = "08-retrieval"
    kind = "retrieval"
    hint = (
        "检索命中后，还要看版本和适用范围。",
        "打开引用。它回答的是预约期限、访客登记，还是另一个场所的规定？",
    )

    def initial(self):
        return dict(booking=None, visitors=None, verified_id=None, searches=[])

    def inspect(self, key, state):
        selected = self.school.attempt(key)["selected_file_ids"]
        b, v = state["booking"], state["visitors"]
        if not selected and not b:
            return Guidance("先在“材料与 Agent 设置”勾选手册和海报，保存选择。")
        if not b or not booking_ok(b):
            return Guidance(
                "先询问预约期限，要求检索并引用现行手册的条款。"
                if not b
                else "预约答案、单位或引用与现行规定不符。请选中现行版，再要求按生效条款回答。",
                bool(selected),
            )
        if not state["verified_id"]:
            return Guidance("打开预约答案的引用，读完现行条款后点击“已核对原文”。", bool(selected))
        if not visitors_ok(v) or b["run_id"] == v["run_id"]:
            return Guidance(
                "另发一轮询问能带几位访客。要求先检索，没有依据时说明还要向谁确认。", bool(selected)
            )
        return Guidance(
            "比较两问的依据，写下判断。也可以换一种问法再试。",
            bool(selected),
            True,
            [b["run_id"], v["run_id"]],
        )

    def transition(self, key, state, action):
        answer = state["booking"]
        require(
            booking_ok(answer) and action["passage_id"] in answer["passage_ids"],
            "这段原文不能支持当前预约答案。请确认版本、期限和单位。",
        )
        state["verified_id"] = action["passage_id"]
        return "已记录你核对过的预约条款。"

    def search(self, run, lesson, args):
        require(args["query"].strip(), "请提供具体的检索词。")
        return retrieve(lesson, run["snapshot"]["selected_file_ids"], args["query"])

    def answer(self, run, args):
        events = self.store.event_list(run["id"])
        searches = results(events, "search_passages")
        ids = args["passage_ids"]
        require(searches and len(set(ids)) == len(ids), "每个问题都要先检索再引用，且不要重复引用同一段。")
        search = searches[-1]
        by_id = {p["passage_id"]: p for p in search["passages"]}
        require(set(ids) <= by_id.keys(), "引用未出现在本次检索结果里，请重新检索后再回答。")
        if args["conclusion"] == "specified":
            require(
                ids and args["amount"] is not None and args["unit"] != "unknown",
                "确定数字需要引用具体条款，并写明数值和单位。",
            )
        else:
            require(
                args["amount"] is None and args["unit"] == "unknown" and args["follow_up"].strip(),
                "缺少依据时不填写数字，请说明还要确认什么。",
            )
        return {
            **args,
            "run_id": run["id"],
            "passages": [by_id[i] for i in ids],
            "query": search["query"],
            "index_version": search["index_version"],
        }

    def complete(self, run, state, events):
        if run["status"] != "completed":
            return "本轮未完整结束，已保留上次完成的回答。"
        searches = results(events, "search_passages")
        state["searches"] = searches[-6:]
        answers = results(events, "answer_with_sources")
        if not answers:
            return "还缺少带依据的结论。请明确要求先检索所选资料，再用引用回答或说明依据不足。"
        for answer in answers:
            if answer["question"] == "booking":
                state.update(booking=answer, verified_id=None, visitors=None)
            else:
                if not state["verified_id"]:
                    return "请先完成预约问题并核对原文，再另发一轮询问访客人数。"
                if not any(
                    s["query"] == answer["query"]
                    and any(p["passage_id"] == "handbook-current-3" for p in s["passages"])
                    for s in searches
                ):
                    state["visitors"] = None
                    return "本次没有查到现行手册的访客部分。请选中现行版，检索访客登记规定。"
                if not visitors_ok(answer) or invents_limit("\n".join(messages(events))):
                    state["visitors"] = None
                    return "手册没有说明人数上限。请让助手撤回推测，明确还需向谁确认访客人数。"
                state["visitors"] = answer
        return None

    def grade(self, attempt_id, view, frozen):
        if not super().grade(attempt_id, view, frozen):
            return False
        state = view["state"]
        if state["verified_id"] != "handbook-current-2":
            return False
        for key, expected in (("booking", "handbook-current-2"), ("visitors", "handbook-current-3")):
            answer = state[key]
            run = self.store.get("run", answer["run_id"])
            events = self.store.event_list(run["id"])
            if answer not in results(events, "answer_with_sources"):
                return False
            if key == "visitors" and invents_limit("\n".join(messages(events))):
                return False
            attempt = self.school.attempt(attempt_id)
            lesson = self.school.catalog.get(self.lesson_id, attempt["lesson_version"])
            actual = retrieve(lesson, run["snapshot"]["selected_file_ids"], answer["query"])
            if actual not in results(events, "search_passages") or not any(
                p["passage_id"] == expected for p in actual["passages"]
            ):
                return False
        return True
