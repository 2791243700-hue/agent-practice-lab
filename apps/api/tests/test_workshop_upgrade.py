"""Exercise the pre-workshop catalog and database without reading any user's data."""

import io
import json
import shutil
import zipfile
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config as MigrationConfig
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from agent_school.main import create_app
from conftest import post
from test_grading import submit
from test_runs import start, wait_run
from test_workshop_assessment import COURSES, perform
from workshop_cases import Lab, key


def test_six_lesson_upgrade_preserves_old_learning_and_is_repeatable(config, tmp_path):
    previous = tmp_path / "previous"
    (previous / "contracts").mkdir(parents=True)
    for name in ("openapi.json", "lesson.schema.json"):
        shutil.copyfile(config.root / "contracts" / name, previous / "contracts" / name)
    for folder in (config.root / "content/lessons").iterdir():
        if folder.is_dir() and int(folder.name[:2]) <= 6:
            shutil.copytree(folder, previous / "content/lessons" / folder.name)

    def active(settings):
        return TestClient(
            create_app(settings),
            base_url="http://127.0.0.1:8000",
            headers={"X-Local-Token": settings.local_token},
        )

    with active(replace(config, root=previous)) as client:
        assert len(client.get("/api/v1/lessons").json()["items"]) == 6
        lab = Lab(client, "01-task")
        old = client.get("/api/v1/lessons/01-task?version=1.0.0").json()
        run = wait_run(client, start(client, lab.attempt, "看看通知", key())["id"])
        tips = client.get("/api/v1/runs/" + run["id"] + "/tips").json()
        answers = {"question_id": "goal-constraints", "option_id": "clear-goal"}
        submission = submit(client, lab.attempt, answers)
        assert not submission["evaluation_passed"]

    # Only this temporary test database is downgraded. The first migration stays unedited.
    engine = create_engine("sqlite:///" + str(config.data_dir / "school.sqlite3"))
    cfg = MigrationConfig()
    cfg.set_main_option("script_location", str(config.root / "apps/api/alembic"))
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0001_initial")
    assert "practice_inbox" not in inspect(engine).get_table_names()
    engine.dispose()
    for index in range(2):
        with active(config) as client:
            lab.client = client
            lab.school = client.app.state.school
            assert len(client.get("/api/v1/lessons").json()["items"]) == 11
            assert client.get("/api/v1/lessons/01-task?version=1.0.0").json() == old
            assert client.get("/api/v1/submissions/" + submission["id"]).json() == submission
            assert client.get("/api/v1/runs/" + run["id"] + "/tips").json() == tips
            if index == 0:
                wait_run(client, start(client, lab.attempt, "列出目标、截止日期和来源。", key())["id"])
                again = submit(client, lab.attempt, answers, key())
                assert again["evaluation_passed"] and not again["passed"]
            response = post(client, "/attempts/" + lab.id + "/exports", {"expected_revision": 1}, key())
            assert response.status_code == 201, response.text
            export = response.json()
            with zipfile.ZipFile(
                io.BytesIO(client.get("/api/v1/exports/" + export["id"] + "/download").content)
            ) as archive:
                record = json.loads(archive.read("learning.json"))
                assert len(record["submissions"]) == len(record["runs"]) == 2
                assert record["attempt"]["lesson_version"] == "1.0.0"


@pytest.mark.parametrize("lesson", COURSES)
def test_five_workshops_export_readable_evidence_without_another_run(client, lesson):
    lab = Lab(client, lesson)
    if lesson == "09-collaboration":
        lab.run("起草通知并核对地点", role_consent=True)
    else:
        perform(lab)
    saved = lab.submit()
    before = len(lab.school.store.list("run"))
    response = post(
        client, "/attempts/" + lab.id + "/exports", {"expected_revision": lab.attempt["revision"]}, key()
    )
    assert response.status_code == 201, response.text
    export = response.json()
    with zipfile.ZipFile(
        io.BytesIO(client.get("/api/v1/exports/" + export["id"] + "/download").content)
    ) as archive:
        summary = archive.read("学习摘要.md").decode()
        record = json.loads(archive.read("learning.json"))
        assert record["activity"] == lab.view()
        assert record["submissions"] == [saved]
        assert "导出时的练习进度" in summary and "演示检查通过，不计正式成绩" in summary
        expected = {
            "07-connectors": "API 实际读到",
            "08-retrieval": "访客人数 · 依据不足",
            "09-collaboration": "复核意见",
            "10-scheduling": "尝试 2 次，重放 1 次，收到 1 封",
            "11-engineering": "缺项暂停，补充后恢复",
        }
        assert expected[lesson] in summary
        assert "test-local-token" not in summary
        if lesson == "11-engineering":
            for case in lab.view()["state"]["cases"]:
                file = case["receipt"]["file"]
                name = f"files/{file['id']}/{file['display_path'].split('/')[-1]}"
                assert name in summary
                assert archive.read(name).decode() == case["receipt"]["preview"]
    assert len(lab.school.store.list("run")) == before
