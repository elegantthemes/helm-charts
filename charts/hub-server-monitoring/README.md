# Hub Server routing alerts

Install this chart as a separate Helm release in the same namespace as
[hub-server](../hub-server). It creates one PrometheusRule. Keeping the two
releases independent lets the alerts survive an application uninstall or a
change to its Ingress host.

Set `host` to the hostname clients use. Set `targetRelease` if the monitored
Ingress, Service and Deployment use a name other than `hub-server`. Keep these
expected values independent of the application during migrations.

```sh
helm template hub-routing charts/hub-server-monitoring \
  --namespace example-app --set-string host=dash.example.invalid
```

## Prerequisites

- A cluster-local Prometheus that selects this namespace and PrometheusRule.
- kube-state-metrics with `kube_ingress_path` including `path_type`,
  `kube_pod_container_info` and `kube_pod_status_ready`.
- The `namespace_workload_pod:kube_pod_owner:relabel` recording rule with
  `workload_type="deployment"`.
- The hub-server ServiceMonitor enabled and scraping the HTTP port. Check that
  `up` includes namespace, service, pod and `endpoint="http"`. The monitored
  pods must include nginx, app and worker-1.

## Responding to an alert

Both warnings have a five-minute hold. Verify the required series and the
warning notification route before enabling the checks.

- **DiviDashTimeIngressChanged**. Check that the exact `/time` path and the
  root prefix use the expected Service. Look for another Ingress claiming
  either path or an API path under the same host.
- **DiviDashTimeBackendMismatch**. Compare the Service's ready EndpointSlices
  with the Deployment pods and ServiceMonitor targets. Check container names,
  the ownership recording rule and scrape errors. A missing series can also
  trigger a warning.

The checks use Kubernetes Ingress resources and discovered scrape targets.
They cannot prove where a CDN forwards requests, inspect Nginx configuration,
distinguish named backend ports or report the loss of the monitoring cluster.
Verify the public route separately when changing infrastructure.

## Offline tests

With Helm, Python 3, PyYAML and promtool on the path, run
`python3 tests/hub-server/test-time-routing.py` from the repository root.
