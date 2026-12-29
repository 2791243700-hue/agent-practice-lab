"""Run the real SDK and application gateway against a local scripted model only."""

import json

import pytest
from agentscope.message import TextBlock, ToolCallBlock
from agentscope.model import ChatResponse

from agent_school.runtime.agentscope_runtime import AgentScopeRuntime
from conftest import post
from runtime_probe import ScriptedModel
from test_activity_harness import complete_design
from test_activity_scheduling import arm
from test_model_assessment import install, provider, response_for
from test_tips import SECRET, checked_profile
from workshop_cases import Lab, key

COURSES = ["07-connectors", "08-retrieval", "09-collaboration", "10-scheduling", "11-engineering"]


class InstructorScript(ScriptedModel):
    def __init__(self, request):
        super().__init__("workshop")
        self.request = request

    async def _call_api(self, model, messages, tools=None, **kwargs):
        lesson = self.request.workshop
        kind = lesson["kind"]
        self.step += 1

        def call(name, **args):
            return ChatResponse(
                content=[
                    ToolCallBlock(
                        id=f"script-{self.step}", name=name, input=json.dumps(args, ensure_ascii=False)
                    )
                ],
                is_last=True,
            )

        text = "请对照本轮工具证据。"
        if kind == "connectors" and self.step == 1:
            return call("query_calendar", event_id="course-report")
        if kind == "retrieval":
            visit = "访客" in self.request.messages[0].content
            if self.step == 1:
                return call("search_passages", query="访客登记" if visit else "实验室 预约 期限 提前")
            if self.step == 2:
                return call(
                    "answer_with_sources",
                    question="visitors" if visit else "booking",
                    conclusion="insufficient" if visit else "specified",
                    amount=None if visit else 2,
                    unit="unknown" if visit else "working_days",
                    passage_ids=["handbook-current-3" if visit else "handbook-current-2"],
                    follow_up="向实验室管理员询问访客人数上限。" if visit else "",
                )
            text = "访客人数须向管理员确认。" if visit else "须提前 2 个工作日。"
        if kind == "collaboration":
            text = {
                "draft": "周五 15:00 在 A301 举行汇报。",
                "review": "根据更正单，将 A301 改为 B204。",
                "revision": "周五 15:00 在 B204 举行汇报。",
            }[lesson["role"]]
        if kind == "scheduling":
            text = "周三交读书报告，周五进行小组汇报。"
        if kind == "harness" and self.step == 1:
            return call("save_harness_output", rows=lesson["rows"])
        return ChatResponse(content=[TextBlock(text=text)], is_last=True)


def perform(lab):
    lesson = lab.attempt["lesson_id"]
    if lesson == "07-connectors":
        lab.action("connect_calendar", scope="read", adapter="api")
        lab.action("check_calendar")
        lab.run("查询汇报日程")
    if lesson == "08-retrieval":
        lab.select("handbook-current", "handbook-old")
        lab.run("预约实验室提前多久？")
        lab.action("verify_passage", passage_id="handbook-current-2")
        lab.run("可以带几位访客？")
    if lesson == "09-collaboration":
        result = lab.run("起草通知，核对地点，按有效来源修订。", role_consent=True)
        assert result["usage"]["model_calls"] == 3
    if lesson == "10-scheduling":
        arm(lab)
        lab.action("advance_clock")
        lab.action("advance_clock")
        lab.action("replay_occurrence")
    if lesson == "11-engineering":
        complete_design(lab)
        lab.action("prepare_input", case="personal", values=["仅供个人整理", "另一次使用"])
        lab.decide()
        lab.action("check_output", case="personal")


@pytest.mark.parametrize("lesson", COURSES)
def test_real_sdk_local_script_requires_both_evidence_and_separate_paid_consent(client, lesson):
    profile = checked_profile(client)
    lab = Lab(client, lesson, mode="live", profile=profile["id"])
    lab.school.runs.runtime = AgentScopeRuntime(InstructorScript)
    params = {
        "assessment": {
            "profile_id": profile["id"],
            "expected_profile_revision": profile["revision"],
            "consent": True,
        }
    }
    seen = []

    def handler(request):
        seen.append(json.loads(json.loads(request.content)["messages"][1]["content"]))
        return provider(response_for(request, passed=len(seen) > 1))

    model = install(client, lab.school, handler)
    try:
        skipped = lab.submit(**params)
        assert not skipped["passed"] and not seen
        assert skipped["model_assessment"]["status"] == "skipped"
        perform(lab)
        view = lab.view()
        assert view["ready_to_submit"]
        for ref in view["evidence_refs"]:
            tips = client.get(f"/api/v1/runs/{ref}/tips").json()["tips"]
            assert tips["usage"]["model_calls"] == 0 and tips["next_steps"]
        body = {
            "attempt_id": lab.id,
            "expected_attempt_revision": lab.attempt["revision"],
            "answers": {
                "kind": "activity_review",
                "activity_revision": view["revision"],
                "explanation": "我核对了这次操作的实际记录。",
            },
        }
        assert post(client, "/submissions", body, key()).status_code == 422
        stale = {**body, **params, "answers": {**body["answers"], "activity_revision": 0}}
        assert post(client, "/submissions", stale, key()).status_code == 409 and not seen
        assert not lab.submit(**params)["passed"] and len(seen) == 1
        nonce = key()
        first = post(client, "/submissions", {**body, **params}, nonce)
        assert first.status_code == 201 and first.json()["passed"]
        assert post(client, "/submissions", {**body, **params}, nonce).json() == first.json()
        assert len(seen) == 2
        assert "activity:review" in seen[0]["sources"]
        payload = json.dumps(seen, ensure_ascii=False)
        assert SECRET not in payload and "仅供个人整理" not in payload
        assert "rules" not in seen[0]["lesson"]
        assert client.get(f"/api/v1/lessons/{lesson}").json()["completed"]
    finally:
        client.portal.call(model.aclose)
