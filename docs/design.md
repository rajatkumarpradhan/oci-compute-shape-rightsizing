# Design: inputs and decision rules

Every instance goes through the same steps in the same order. The first step
that applies decides the outcome, so a refusal never turns into a guess.

1. **Unknown shape.** The shape is not in the catalog, so neither a size bound
   nor a price is known. Status `unknown_shape`, severity medium.
2. **Short window.** Fewer samples than `min_window_hours` (72 by default).
   A short window says nothing about a weekly peak. Status
   `insufficient_data`, severity medium.
3. **Fixed shape.** `flexible: false` means the instance is replaced, not
   resized, so a plan cannot carry the change. Status `fixed_shape`, severity
   medium.
4. **Target size.** The peak is the 95th percentile of the samples, not the
   maximum: one bad hour should not hold a fleet at twice its size. The target
   keeps that peak at `target_utilization` (60% by default):
   `required_ocpus = p95_cpu / 100 * ocpus / target`, rounded up to the shape's
   step, and the same for memory rounded up to whole GB. Both are clamped to
   the shape's bounds.
5. **Scale up wins over everything else.** If the target is larger than the
   current size, the instance needs room, whatever its samples look like.
   Status `scale_up`, severity high.
6. **Burst guard.** A shrink is refused when more than `max_burst_ratio` (2%)
   of samples sit at or above `burst_threshold_pct` (85%) CPU. A bucket that
   spikes on every deploy would fit a smaller shape on average and still hurt
   at the peak. Status `bursty`, severity high.
7. **No change.** The target equals the current size, or the saving is below
   `min_savings_monthly` (5.00 by default), which is not worth a maintenance
   window.
8. **Downsize.** Everything else. The saving is the current monthly price
   minus the target monthly price at `billing_hours` (730 by default), and the
   annual figure is twelve times that.

Confidence is `high` when the window covers a full week
(`confidence_window_hours`) and no sample reached the burst threshold, and
`medium` otherwise. A `medium` downsize is still a downsize; the label is
there so a reviewer knows the sample was thin.

## What the tool does not do

- It does not resize anything. It reads a snapshot and prints a plan; the
  Terraform module is how a chosen size is applied.
- It does not know about instance pools, autoscaling policies, placement or
  the boot volume. A shape change on an instance in a pool has to be made on
  the pool configuration.
- It does not model OCPU baselines for burstable shapes, because the catalog
  format has no baseline field yet.
- It does not fetch prices. The catalog carries the rates, and the sample
  rates are illustrative.

# Input formats

The advisor reads two JSON files and nothing else. Both are plain JSON so a
report can be reproduced from a snapshot without any OCI access.

## Metrics snapshot

```json
{
  "collected_at": "2026-12-21T00:05:00Z",
  "instances": [
    {
      "instance_id": "ocid1.instance.oc1.ap-mumbai-1.anrg6ljr0001",
      "name": "web-01",
      "shape": "VM.Standard.E5.Flex",
      "ocpus": 8,
      "memory_gb": 64,
      "window_hours": 168,
      "samples": [
        {"ts": "2026-12-14T00:00:00Z", "cpu_pct": 11.4, "mem_pct": 33.9}
      ]
    }
  ]
}
```

| field | meaning |
| --- | --- |
| `collected_at` | optional ISO 8601 timestamp of the export |
| `instances[].instance_id` | instance OCID; must be unique in the file |
| `instances[].name` | display name used in the report |
| `instances[].shape` | shape name, looked up in the catalog |
| `instances[].ocpus`, `memory_gb` | the size the instance runs at now |
| `instances[].window_hours` | hours the samples cover |
| `instances[].samples[]` | `ts` (ISO 8601), `cpu_pct` and `mem_pct` in 0..100 |

`samples/` was built from the two OCI Monitoring metrics that back a
rightsizing decision: `CpuUtilization` and `MemoryUtilization` at one hour
resolution. Nothing in the package calls Monitoring itself; export the samples
with the CLI or the API and write them in this shape.

The loader rejects a snapshot instead of guessing: a missing name, a
percentage outside 0..100, a timestamp that is not ISO 8601, a zero OCPU
count, an empty sample list or the same instance twice all stop the run with a
message naming the instance.

## Shape catalog

```json
{
  "shapes": [
    {
      "name": "VM.Standard.E5.Flex",
      "family": "E5",
      "flexible": true,
      "min_ocpus": 1,
      "max_ocpus": 64,
      "ocpu_step": 1,
      "min_memory_gb": 1,
      "max_memory_gb": 1024,
      "price_per_ocpu_hour": 0.0304,
      "price_per_gb_hour": 0.00191
    }
  ]
}
```

`ocpu_step` is counted from `min_ocpus`, which is how a flexible shape is
sized: with `min_ocpus = 1` and `ocpu_step = 2` the valid sizes are 1, 3, 5.
A shape with `flexible: false` can only be used at exactly `min_ocpus` and
`min_memory_gb`, because a fixed shape is replaced rather than resized.

The rates in `samples/catalog.json` are illustrative numbers chosen for the
sample run. They are not a quoted OCI price list. Replace them with the rates
from your own tenancy before you use a number from this tool in a decision.
