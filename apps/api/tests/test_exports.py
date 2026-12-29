import io
import json
import zipfile

import pytest

from conftest import create_attempt, post
from test_credentials import configure, make_profile
from test_grading import submit
from test_runs import start, wait_run


def test_summary_dates_cross_midnight_in_shanghai_even_with_an_ascii_locale(monkeypatch):
    from datetime import datetime

    from agent_school import activity_summary

    class AsciiLocaleTime(datetime):
        def strftime(self, fmt):
            fmt.encode("ascii")
            return super().strftime(fmt)

    monkeypatch.setattr(activity_summary, "datetime", AsciiLocaleTime)
    assert activity_summary.local_time("2026-12-31T16:05:59Z") == "01 月 01 日 00:05"
    assert activity_summary.local_time("2026-12-07T08:01:00+08:00") == "12 月 07 日 08:01"


def test_export_freezes_learning_data_and_excludes_model_connections(client):
    configure(client, make_profile(client))
    a = create_attempt(client)
    run = start(client, a)
    wait_run(client, run["id"])
    response = post(
        client, "/attempts/" + a["id"] + "/exports", {"expected_revision": 1}, "export-operation-key"
    )
    assert response.status_code == 201, response.text
    info = response.json()
    raw = client.get("/api/v1/exports/" + info["id"] + "/download")
    assert raw.status_code == 200
    assert raw.headers["content-type"].startswith("application/zip")
    with zipfile.ZipFile(io.BytesIO(raw.content)) as archive:
        assert "learning.json" in archive.namelist()
        content = archive.read("learning.json").decode()
        assert "secret-test-key" not in content
        assert "https://model.example" not in content
        assert "profile_id" not in content
        assert "test-local-token" not in content
    assert client.get("/api/v1/exports/" + info["id"]).json() == info


@pytest.mark.parametrize("fail_zip_write", [False, True])
def test_export_reads_current_materials_without_copying_submission_snapshots(
    client, monkeypatch, fail_zip_write
):
    school = client.app.state.school
    attempt = create_attempt(client, "02-context")
    answers = {"facts": [{"task_id": "submit-summary", "due_date": "2026-11-04", "source_id": "notice-week"}]}
    submission = submit(client, attempt, answers)
    snapshots = school.config.data_dir / "snapshots"
    stored = snapshots / submission["id"]
    source = stored / "notice-week"
    original = source.read_bytes()
    updated = original + b"\nUpdated local material."
    school.workspace.physical(attempt["id"], "notice-week").write_bytes(updated)
    temporary_copies = []
    freeze = school.workspace.freeze

    def track_freeze(attempt_id, snapshot_id):
        temporary_copies.append(snapshot_id)
        return freeze(attempt_id, snapshot_id)

    monkeypatch.setattr(school.workspace, "freeze", track_freeze)
    if fail_zip_write:
        write = zipfile.ZipFile.writestr

        def fail_current_file(archive, name, data, *args, **kwargs):
            if name.startswith("files/"):
                raise OSError("synthetic archive failure")
            return write(archive, name, data, *args, **kwargs)

        monkeypatch.setattr(zipfile.ZipFile, "writestr", fail_current_file)

    response = post(client, f"/attempts/{attempt['id']}/exports", {"expected_revision": 1}, "export-cleanup")

    assert response.status_code == (500 if fail_zip_write else 201), response.text
    assert temporary_copies == []
    assert list(snapshots.iterdir()) == [stored]
    assert source.read_bytes() == original
    if not fail_zip_write:
        raw = client.get(f"/api/v1/exports/{response.json()['id']}/download")
        assert raw.status_code == 200
        with zipfile.ZipFile(io.BytesIO(raw.content)) as archive:
            current = next(name for name in archive.namelist() if name.startswith("files/notice-week/"))
            assert archive.read(current) == updated
            assert archive.read(f"submissions/{submission['id']}/notice-week") == original


def test_export_removes_zip_if_metadata_transaction_rolls_back(client, monkeypatch):
    school = client.app.state.school
    attempt = create_attempt(client)
    original_put = school.store.put

    def put(kind, key, value, *args, **kwargs):
        if kind == "idempotency":
            raise OSError("synthetic idempotency failure")
        return original_put(kind, key, value, *args, **kwargs)

    monkeypatch.setattr(school.store, "put", put)
    response = post(client, f"/attempts/{attempt['id']}/exports", {"expected_revision": 1}, "export-rollback")
    assert response.status_code == 500
    assert school.store.list("export") == []
    assert not list((school.config.data_dir / "exports").glob("*.zip"))


def test_learning_summary_pairs_completed_answers_and_cached_tips_with_each_round(client, monkeypatch):
    school = client.app.state.school

    async def unexpected_model_call(*args, **kwargs):
        raise AssertionError("Export must only read saved Tips")

    monkeypatch.setattr(school.tips, "request_model", unexpected_model_call)
    attempt = create_attempt(client)
    first = start(client, attempt, text="帮我阅读课程通知")
    wait_run(client, first["id"])
    second = start(client, attempt, text="列出通知里的截止日期", key="second-export-run")
    wait_run(client, second["id"])
    advice = {
        "assessment": "已明确交付形式。",
        "gaps": ["尚缺日期。"],
        "next_steps": ["把日期也列出来。"],
        "evidence": ["回答里有两项待办。"],
    }
    school.store.put(
        "tips",
        first["id"],
        {**advice, "profile_id": "private-profile", "model": "private-model", "api_key": "private-key"},
    )
    response = post(client, f"/attempts/{attempt['id']}/exports", {"expected_revision": 1}, "export-two-runs")
    assert response.status_code == 201, response.text
    raw = client.get(f"/api/v1/exports/{response.json()['id']}/download")
    with zipfile.ZipFile(io.BytesIO(raw.content)) as archive:
        learning = archive.read("learning.json").decode()
        summary = archive.read("学习摘要.md").decode()
    runs = json.loads(learning)["runs"]
    assert [(r["id"], r["tips"]) for r in runs] == [(first["id"], advice), (second["id"], None)]
    for private in ("private-profile", "private-model", "private-key", "api_key"):
        assert private not in learning and private not in summary
    first_round, second_round = summary.split("## 第 2 轮")
    assert first["input_text"] in first_round and second["input_text"] in second_round
    assert first_round.count("【演示】") == second_round.count("【演示】") == 1
    for message in [advice["assessment"], *advice["gaps"], *advice["next_steps"], *advice["evidence"]]:
        assert message in first_round and message not in second_round
    assert "尚未生成 Tips" in second_round and "尚未生成 Tips" not in first_round
