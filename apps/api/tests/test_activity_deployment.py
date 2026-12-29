import socket

from test_activity_harness import CONFIG, complete_design
from workshop_cases import Lab


def test_loopback_instance_is_bounded_and_rechecks_after_restart_and_rollback(client):
    lab = Lab(client, "11-engineering")
    complete_design(lab)
    first = lab.action("deploy_release", version=1)["state"]["instance"]
    assert first["verified"]
    instance = lab.school.harness.instance
    assert instance.attempt_id == lab.id and instance.process.poll() is None
    lab.action("instance_input", values=["检查音响", ""])
    lab.send(status=422)
    lab.action("supplement_input", values=["检查音响", "小黄"])
    lab.decide("deny")
    assert not lab.action("probe_instance")["state"]["instance"]["artifact"]
    lab.decide()
    current = lab.action("check_output", case="personal")["state"]
    artifact = current["cases"][-1]["receipt"]["file"]
    assert current["instance"]["artifact"] == artifact["display_path"]
    restarted = lab.action("restart_instance")["state"]["instance"]
    assert (
        restarted["restarts"] == 1
        and restarted["verified"]
        and restarted["release_id"] == first["release_id"]
    )
    assert restarted["artifact"] == artifact["display_path"]
    lab.action("save_harness", config={**CONFIG, "name": "第二版", "format": "list"})
    assert lab.action("deploy_release", version=2)["state"]["instance"]["version"] == 2
    rollback = lab.action("deploy_release", version=1)
    assert rollback["state"]["instance"]["version"] == 1 and rollback["ready_to_submit"]
    lab.action("deploy_release", version=1, command="custom", status=422)
    port = instance.port
    assert lab.action("stop_instance")["state"]["instance"]["status"] == "stopped"
    with socket.socket() as s:
        s.settimeout(1)
        assert s.connect_ex(("127.0.0.1", port)) != 0
    assert lab.submit()["evaluation_passed"]


def test_instance_does_not_trust_a_cached_file_or_another_experiment(client):
    lab = Lab(client, "11-engineering")
    complete_design(lab)
    lab.action("deploy_release", version=1)
    other = Lab(client, "11-engineering")
    other.action("save_harness", config=CONFIG)
    other.action("deploy_release", version=1, status=409)
    lab.action("instance_input", values=["通知成员", "小江"])
    lab.decide()
    item = lab.action("check_output", case="personal")["state"]["cases"][-1]
    path = lab.school.workspace.physical(lab.id, item["receipt"]["file"]["id"])
    path.unlink()
    view = lab.action("restart_instance")
    assert not view["state"]["instance"]["verified"]
    assert view["ready_to_submit"]


def test_instance_launch_failure_is_local_and_unrelated_to_mandatory_grading(client, monkeypatch):
    import subprocess

    lab = Lab(client, "11-engineering")
    complete_design(lab)

    def fail(*args, **kwargs):
        raise OSError("unable to start")

    monkeypatch.setattr(subprocess, "Popen", fail)
    instance = lab.action("deploy_release", version=1)["state"]["instance"]
    assert instance["status"] == "unavailable" and not instance["verified"]
    assert lab.submit()["evaluation_passed"]


def test_instance_does_not_use_an_occupied_port_or_leave_a_stale_process(client):
    lab = Lab(client, "11-engineering")
    lab.action("save_harness", config=CONFIG)
    instance = lab.school.harness.instance
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        taken = occupied.getsockname()[1]
        assert lab.action("deploy_release", version=1)["state"]["instance"]["verified"]
        assert instance.port != taken
        child = instance.process
        # Simulate loss of the parent's write end. The worker must exit on EOF.
        child.stdin.close()
        child.wait(timeout=5)
        assert not lab.action("probe_instance")["state"]["instance"]["verified"]
        assert lab.action("restart_instance")["state"]["instance"]["verified"]
        assert instance.port != taken
        current = instance.process
        lab.action("stop_instance")
        assert current.poll() is not None
        assert occupied.getsockname() == ("127.0.0.1", taken)
