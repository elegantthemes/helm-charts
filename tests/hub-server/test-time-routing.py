#!/usr/bin/env python3
"""Test the rendered monitoring release offline with Helm, PyYAML and promtool."""
from pathlib import Path
import subprocess
import tempfile

import yaml

CHART = Path(__file__).resolve().parents[2] / "charts/hub-server-monitoring"
NS = "example-app"
HOST = "dash.example.invalid"
TARGET = "example-hub"
INGRESS = "DiviDashTimeIngressChanged"
BACKEND = "DiviDashTimeBackendMismatch"


def route(path, kind, service=TARGET, namespace=NS, ingress=TARGET):
    return (f'kube_ingress_path{{namespace="{namespace}",ingress="{ingress}",'
            f'host="{HOST}",path="{path}",path_type="{kind}",service_name="{service}"}}')


def pod(name):
    labels = f'namespace="{NS}",pod="{name}"'
    return {
        "target": f'up{{{labels},service="{TARGET}",endpoint="http"}}',
        "owner": (f'namespace_workload_pod:kube_pod_owner:relabel{{{labels},'
                  f'workload="{TARGET}",workload_type="deployment"}}'),
        "ready": f'kube_pod_status_ready{{{labels},condition="true"}}',
        **{c: f'kube_pod_container_info{{{labels},container="{c}"}}'
           for c in ("app", "nginx", "worker-1")},
    }


def scenarios():
    base = {"time": route("/time", "Exact"), "root": route("/", "Prefix"), **pod("hub-a")}
    other = {"second-" + k: v for k, v in pod("hub-b").items()}
    yield "healthy rollout", {**base, **other}, []
    yield "missing time route", without(base, "time"), [INGRESS]
    yield "time becomes prefix", dict(base, time=route("/time", "Prefix")), [INGRESS]
    yield "different clock service", dict(base, time=route("/time", "Exact", "clock")), [INGRESS]
    yield "different API service", dict(base, root=route("/", "Prefix", "api")), [INGRESS]
    yield "API path overrides root", dict(base, extra=route("/api/v1", "Prefix", "api")), [INGRESS]
    yield "other namespace", dict(base, extra=route("/time", "Exact", namespace="other")), [INGRESS]
    yield "unrelated hostname", dict(base, extra=base["time"].replace(HOST, "else.invalid")), []
    yield "unowned target", {**base, "extra": other["second-target"]}, [BACKEND]
    yield "ready pod omitted", {**base, **without(other, "second-target")}, [BACKEND]
    yield "worker missing", without(base, "worker-1"), [BACKEND]
    yield "nginx missing", {**base, **without(other, "second-nginx")}, [BACKEND]
    yield "app missing", without(base, "app"), [BACKEND]
    yield "no targets", without(base, "target"), [BACKEND]
    yield "all scrapes failing", dict(base, target=(base["target"], "0x14")), [BACKEND]
    yield "brief scrape failure", dict(base, target=(base["target"], "0x4 1x9")), []
    yield "app removed", {}, [INGRESS, BACKEND]


def without(series, key):
    return {k: value for k, value in series.items() if k != key}


def build_case(rules, name, series, alerts):
    inputs = []
    for value in series.values():
        metric, values = value if isinstance(value, tuple) else (value, "1x14")
        inputs.append({"series": metric, "values": values})
    checks = []
    for when in ("4m30s", "6m"):
        for alert in (INGRESS, BACKEND):
            expected = []
            if alert in alerts and when == "6m":
                expected.append({
                    "exp_labels": {"severity": "warning", "namespace": NS,
                                   "host": HOST, "service": TARGET},
                    "exp_annotations": rules[alert]["annotations"],
                })
            checks.append({"alertname": alert, "eval_time": when, "exp_alerts": expected})
    return {"name": name, "interval": "30s", "input_series": inputs, "alert_rule_test": checks}


def main():
    command = ["helm", "template", "monitor", str(CHART), "--namespace", NS]
    missing = subprocess.run(command, capture_output=True, text=True)
    assert missing.returncode and "Set host" in missing.stderr
    output = subprocess.check_output(
        command + ["--set-string", f"host={HOST},targetRelease={TARGET}"], text=True)
    resource = yaml.safe_load(output)
    assert resource["kind"] == "PrometheusRule" and resource["metadata"]["namespace"] == NS
    spec = resource["spec"]
    rules = {r["alert"]: r for group in spec["groups"] for r in group["rules"]}
    assert set(rules) == {INGRESS, BACKEND}
    tests = [build_case(rules, *case) for case in scenarios()]
    fixture = {"rule_files": ["rules.yml"], "evaluation_interval": "30s", "tests": tests}
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "rules.yml").write_text(yaml.safe_dump(spec))
        Path(tmp, "test.yml").write_text(yaml.safe_dump(fixture))
        subprocess.run(["promtool", "check", "rules", "rules.yml"], cwd=tmp, check=True)
        subprocess.run(["promtool", "test", "rules", "test.yml"], cwd=tmp, check=True)
    print(f"{len(tests)} time routing scenarios passed")


if __name__ == "__main__":
    main()
