"""Free tests: a message whose handling crashed is retried exactly once, never twice."""

from tests.services.test_back_office_retry import make, run, status


def test_crash_then_retry_runs_the_work_exactly_once(tmp_path):
    path, seen, state = make(tmp_path, [("C1", "new_case_brief", 300)]), [], {"crash": True}

    async def handler(content):
        if state["crash"]:
            raise RuntimeError("service died mid-case")
        seen.append(content["case_id"])

    assert run(path, handler) == [("C1", "retry failed")]
    assert seen == [] and status(path) == {"m0": "new"}
    state["crash"] = False
    assert run(path, handler) == [("C1", "retried")]
    assert seen == ["C1"] and status(path) == {"m0": "done"}
    assert run(path, handler) == []
    assert seen == ["C1"]