import pytest
from agentscope.message import ToolCallBlock
from agentscope.model import ChatResponse

from conftest import create_attempt
from runtime_probe import ScriptedModel
from test_runs import start, wait_run
from test_tips import checked_profile


@pytest.mark.parametrize(
    "scenario,tool_calls,writes,state",
    [
        ("read", 1, 0, "completed"),
        ("deny", 1, 0, "completed"),
        ("cancel", 0, 0, "cancelled"),
        ("malformed", 0, 0, "failed"),
    ],
)
async def test_sdk_probe_enforces_tool_boundary(scenario, tool_calls, writes, state):
    from runtime_probe import probe_runtime

    result = await probe_runtime(scenario)
    assert len(result.tool_calls) == tool_calls
    assert result.writes == writes
    assert result.terminal_state == state
    assert "test-secret-runtime" not in repr(result.events)


async def test_sdk_probe_approval_executes_once():
    from runtime_probe import probe_runtime

    result = await probe_runtime("approve")
    assert result.writes == 1
    assert result.terminal_state == "completed"


def test_live_run_reports_approval_expiry(client, monkeypatch):
    class ApprovalModel(ScriptedModel):
        async def _call_api(self, model, messages, tools=None, **kwargs):
            return ChatResponse(
                content=[
                    ToolCallBlock(
                        id="offline-approval",
                        name="save_todos",
                        input='{"items":[{"task_id":"todo-1","title":"Write summary",'
                        '"due_date":"2026-11-04","source_id":"notice-week"}]}',
                    )
                ],
                is_last=True,
            )

    school = client.app.state.school
    monkeypatch.setattr(school.config, "approval_timeout", 0.01)
    monkeypatch.setattr(school.runs.runtime, "model_factory", lambda request: ApprovalModel("approval"))
    profile = checked_profile(client)
    attempt = create_attempt(client, "04-permission", mode="live")
    run = start(client, attempt, text="请保存待办。", profile_id=profile["id"])
    failed = wait_run(client, run["id"])
    events = client.get(f"/api/v1/runs/{run['id']}/event-history").json()["items"]
    decision = next(event for event in events if event["kind"] == "approval.decided")

    assert decision["payload"]["approval"]["status"] == "expired"
    assert failed["status"] == "failed"
    assert failed["error"]["error"]["code"] == "APPROVAL_EXPIRED"
    assert events[-1]["kind"] == "run.failed"
    assert events[-1]["payload"]["error"]["error"]["code"] == "APPROVAL_EXPIRED"
