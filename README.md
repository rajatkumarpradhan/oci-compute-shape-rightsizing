# oci-compute-shape-rightsizing

Decide whether a compute instance is bigger than the load it carries, and by
how much, from an OCI Monitoring sample snapshot. The tool reads a metrics
export and a shape catalog, then prints a per instance plan with the monthly
and yearly saving. It changes nothing on its own.

```
compute shape rightsizing report
instances: 12 (downsize=5, fixed_shape=1, insufficient_data=1, no_change=1, scale_up=3, unknown_shape=1)
current spend: 3362.33/month
after changes: 2134.56/month
savings: 1227.77/month, 14733.24/year

instance            shape                        now      target   save/mo  status
----------------------------------------------------------------------------------
web-01              VM.Standard.E5.Flex        8/64G       3/42G    141.63  downsize
api-01              VM.Standard.E5.Flex      16/128G     10/120G    144.30  downsize
batch-01            VM.Standard.E5.Flex        4/32G       6/37G    -51.35  scale_up
cache-01            VM.Standard.A1.Flex        8/64G      10/52G     -1.46  scale_up
legacy-01           VM.Standard2.4             4/64G           -      0.00  fixed_shape
short-01            VM.Standard.E5.Flex        4/32G           -      0.00  insufficient_data
ghost-01            VM.Standard.X9.Flex        2/16G           -      0.00  unknown_shape
db-01               VM.Standard.E5.Flex       8/128G       3/99G    151.40  downsize
worker-01           VM.Standard.E5.Flex        4/32G       5/33G    -23.58  scale_up
edge-01             VM.Standard.A1.Flex        2/16G       2/13G      3.28  no_change
search-01           VM.Standard.E5.Flex       12/96G       5/73G    187.42  downsize
ml-trainer-01       VM.Standard.E5.Flex      32/256G     14/110G    603.02  downsize

findings:
  [high] batch-01: p95 CPU 80.05% and memory 67.7% need 6 OCPU / 37 GB at 60% target load
  [high] cache-01: p95 CPU 70.24% and memory 48.75% need 10 OCPU / 52 GB at 60% target load
  [high] worker-01: p95 CPU 64.48% and memory 61.53% need 5 OCPU / 33 GB at 60% target load
  [medium] ghost-01: VM.Standard.X9.Flex is not in the shape catalog, so no price or size bound is known
  [medium] legacy-01: VM.Standard2.4 is a fixed shape; changing size means a shape change, not a resize
  [medium] short-01: 48h of samples is under the 72h minimum
```

Those numbers come from `samples/metrics.json`, twelve instances over seven
days at one sample per six hour aggregate, and `samples/catalog.json`. The
rates in the catalog are illustrative numbers chosen for the sample run, not a
quoted OCI price list; see [Deployment status](#deployment-status).

## Why the 95th percentile

A fleet sized on the maximum pays for the worst hour of the week. A fleet
sized on the average melts during it. The 95th percentile is the usual
compromise: one sample in twenty may run hot, and the rest of the week pays
for what it uses. The target keeps that peak at 60% of the new shape, which
leaves room for the next release without another resize. Every threshold is a
flag, and [docs/design.md](docs/design.md) records the order the checks run in
and why each one exists.

## What it refuses to do

Seven of the twelve sample instances get no resize, and each refusal is a
decision rather than a silence:

| instance | outcome | why |
| --- | --- | --- |
| `batch-01` | `scale_up` | needs more room |
| `cache-01` | `scale_up` | needs more room |
| `legacy-01` | `fixed_shape` | a fixed shape is replaced, not resized |
| `short-01` | `insufficient_data` | the sample window is too short |
| `ghost-01` | `unknown_shape` | the shape is not in the catalog |
| `worker-01` | `scale_up` | needs more room |
| `edge-01` | `no_change` | the saving is not worth a maintenance window |

The refusals matter as much as the savings. A tool that only ever recommends a
smaller shape would be dangerous; this one has to say no, and say why, before
a reviewer trusts a yes.

## Quick start

```bash
git clone https://github.com/rajatkumarpradhan/oci-compute-shape-rightsizing
cd oci-compute-shape-rightsizing

make test        # unit tests
make report      # the sample report above
```

Analyse your own snapshot:

```bash
python3 -m shapefit.cli metrics.json --catalog catalog.json --json --out report.json
python3 -m shapefit.cli metrics.json --catalog catalog.json --fail-on high
```

`--fail-on high` exits 2 when a high finding is present, so a scheduled job
can treat "an instance is overloaded" as a failure and everything else as
information. Exit codes: `0` clean, `1` bad input, `2` findings at the chosen
severity or worse. Other flags: `--target-utilization 0.6`,
`--min-window-hours 72`, `--min-savings 5.0`.

## Input formats

Two JSON files, documented in [docs/design.md](docs/design.md): the metrics
snapshot (per instance `shape`, `ocpus`, `memory_gb`, `window_hours` and
`cpu_pct` / `mem_pct` samples) and the shape catalog (size bounds,
`ocpu_step`, and the hourly rates). The loader rejects a malformed snapshot
with a message naming the instance instead of guessing.

## Applying a size

`terraform/modules/shape_resize` plans one instance at a chosen flexible size,
with the validations that matter for a resize: a `.Flex` shape, 1 to 64 OCPUs,
memory between one GB per OCPU and 1024 GB. `terraform/environments/dev` wires
the module to the recommended size for `web-01` and prints the monthly
estimate.

```bash
cd terraform/environments/dev
terraform init -backend=false
terraform test
```

## Tests

```
python3 -m unittest discover -s tests -v     # 76 tests
terraform test                              # 6 runs, 6 assertions, 3 expected failures
```

The unit tests cover the percentile, the rounding to the shape step, every
decision status, the price arithmetic, the report totals and ordering, the CLI
exit codes and each loader rejection. The Terraform tests run against a mocked
provider, so they need no credentials.

## Repository layout

```
shapefit/            catalog, metrics, recommendation, report and CLI
tests/               unit tests
samples/             twelve instance snapshot, shape catalog, generator
docs/                input formats and the decision rules
terraform/           shape_resize module and the dev environment
.github/workflows/   CI: fmt, validate, terraform test, python 3.10-3.12
```

## Deployment status

**Not deployed.** Nothing in this repository has run against a real OCI
tenancy. The unit tests and the Terraform tests run locally and in CI with a
mocked provider; the numbers in the sample report come from a generated
snapshot, not from a live fleet. `samples/metrics.json` is synthetic: samples
built by `tools/gen_sample.py` with a fixed seed so the report is reproducible.
The rates in `samples/catalog.json` are illustrative and are not a quoted OCI
price list. Replace the snapshot and the catalog with an export from your own
tenancy before acting on a recommendation, and treat a resize as a change that
needs a maintenance window and a rollback size.

## Limits

- One instance at a time; no instance pool or autoscaling policy awareness.
- CPU and memory only. Network, disk throughput and GPU shapes are not modelled.
- No baseline field for burstable shapes, so those are reported as unknown.
- The catalog is the only price source, and the sample rates are made up.

MIT licensed.
