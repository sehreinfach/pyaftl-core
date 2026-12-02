import os
import re
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# kube.py loads the kubeconfig at import time; no cluster is needed for these tests
with patch("kubernetes.config.load_kube_config"):
    import app as app_module
    from actions import kube
    from kubernetes.client.exceptions import ApiException

HOSTS_50 = [f"eap{n:04d}.infet.ejpd.admin.ch" for n in range(50)]


# ---------------------------------------------------------------------------
# POST /job/run/group with the "slices" parameter
# ---------------------------------------------------------------------------

@pytest.fixture
def group_run(monkeypatch):
    """replaces git, inventory, kubernetes and db with fakes; returns the recorded calls"""
    recorded = {"jobs": [], "logged": []}
    monkeypatch.setattr(app_module.git, "git_pull", lambda repo: None)
    monkeypatch.setattr(app_module.kube, "read_group_hosts", lambda group, sections: list(HOSTS_50))

    class FakeKubernetes:
        def setup_jobs(self, host_slices, playbook=None, group=None):
            recorded["jobs"].append({"host_slices": host_slices, "playbook": playbook, "group": group})
            return [f"job-{i}" for i in range(1, len(host_slices) + 1)]

    monkeypatch.setattr(app_module.kube, "Kubernetes", FakeKubernetes)
    monkeypatch.setattr(app_module.db, "log_job_start", lambda **kw: recorded["logged"].append(kw))
    app_module.app.config["TESTING"] = True
    return recorded


def post_group(**body):
    return app_module.app.test_client().post("/job/run/group", json={"playbook": "eap", "group": "eap", **body})


def test_slices_5_of_50_hosts_starts_5_pods_with_10_hosts_each(group_run):
    response = post_group(slices=5)
    assert response.status_code == 200
    assert response.get_json() == "OK"
    host_slices = group_run["jobs"][0]["host_slices"]
    assert [len(s) for s in host_slices] == [10] * 5
    assert [h for s in host_slices for h in s] == HOSTS_50
    # one db line per pod, each with its own slice and job uid
    assert len(group_run["logged"]) == 5
    assert group_run["logged"][0]["host"] == ",".join(HOSTS_50[:10])
    assert [entry["runner_uid"] for entry in group_run["logged"]] == [f"job-{i}" for i in range(1, 6)]


def test_slices_10_of_50_hosts_starts_10_pods_with_5_hosts_each(group_run):
    response = post_group(slices=10)
    assert response.status_code == 200
    host_slices = group_run["jobs"][0]["host_slices"]
    assert [len(s) for s in host_slices] == [5] * 10
    assert len(group_run["logged"]) == 10


def test_without_slices_parameter_one_pod_gets_all_hosts(group_run):
    response = post_group()
    assert response.status_code == 200
    host_slices = group_run["jobs"][0]["host_slices"]
    assert len(host_slices) == 1
    assert host_slices[0] == HOSTS_50
    assert len(group_run["logged"]) == 1


def test_slices_given_as_string_is_accepted(group_run):
    response = post_group(slices="5")
    assert response.status_code == 200
    assert len(group_run["jobs"][0]["host_slices"]) == 5


@pytest.mark.parametrize("slices", [0, -3, "abc", 2.5, True])
def test_invalid_slices_returns_400_and_starts_nothing(group_run, slices):
    response = post_group(slices=slices)
    assert response.status_code == 400
    assert "slices must be an integer >= 1" in response.get_json()["error"]
    assert group_run["jobs"] == []
    assert group_run["logged"] == []


def test_slices_greater_than_host_count_returns_400(group_run, monkeypatch):
    monkeypatch.setattr(app_module.kube, "read_group_hosts", lambda group, sections: HOSTS_50[:3])
    response = post_group(slices=4)
    assert response.status_code == 400
    assert response.get_json()["error"] == "slices (4) must not be greater than the number of hosts (3)"
    assert group_run["jobs"] == []


# ---------------------------------------------------------------------------
# kube.py: one Job per slice, each limited to its own hosts
# ---------------------------------------------------------------------------

def make_kubernetes():
    k8s = kube.Kubernetes()
    k8s.core_api = MagicMock()
    k8s.batch_api = MagicMock()
    # the suspended CronJob does not exist yet -> it gets created once
    k8s.batch_api.read_namespaced_cron_job.side_effect = ApiException(status=404)
    k8s.batch_api.create_namespaced_cron_job.return_value = SimpleNamespace(
        metadata=SimpleNamespace(name="pyaftl-runner", uid="cron-uid")
    )
    return k8s


def limits_of(k8s):
    """returns the --limit value of every Job created, in creation order"""
    limits = []
    for call in k8s.batch_api.create_namespaced_job.call_args_list:
        job = call.args[1]
        script = job.spec.template.spec.containers[0].args[0]
        limits.append(re.search(r"--limit (\S+)", script).group(1))
    return limits


def test_setup_jobs_creates_one_job_per_slice_with_its_hosts():
    k8s = make_kubernetes()
    host_slices = [HOSTS_50[i:i + 10] for i in range(0, 50, 10)]
    job_names = k8s.setup_jobs(host_slices=host_slices, playbook="eap", group="eap")

    assert k8s.batch_api.create_namespaced_job.call_count == 5
    assert limits_of(k8s) == [",".join(s) for s in host_slices]
    assert job_names == [f"pyaftl-runner-{k8s.random_id}-{i}" for i in range(1, 6)]
    # every slice gets its own pod name
    pod_names = [c.args[1].spec.template.metadata.name for c in k8s.batch_api.create_namespaced_job.call_args_list]
    assert len(set(pod_names)) == 5
    # the CronJob is created once and owns every Job
    assert k8s.batch_api.create_namespaced_cron_job.call_count == 1
    for call in k8s.batch_api.create_namespaced_job.call_args_list:
        owner = call.args[1].metadata.owner_references[0]
        assert (owner.kind, owner.name, owner.uid) == ("CronJob", "pyaftl-runner", "cron-uid")


def test_setup_job_single_run_keeps_plain_job_name_and_limit():
    k8s = make_kubernetes()
    job_name = k8s.setup_job(host="eap0010.infet.ejpd.admin.ch", playbook="eap", group="eap")
    assert job_name == f"pyaftl-runner-{k8s.random_id}"
    assert limits_of(k8s) == ["eap0010.infet.ejpd.admin.ch"]
