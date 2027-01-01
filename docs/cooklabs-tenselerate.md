# TENSELERATE as Hercules local provider

`hercules model` lists **TENSELERATE** first. Pick it. Empty API key is fine
(saved as the local placeholder `local`). Default endpoint is
`http://127.0.0.1:8080/v1`. If llama-server is up, the picker uses its
`/v1/models` list. If it is down, the model name stays `tenselerate`.

```bash
hercules model          # choose TENSELERATE
hercules doctor         # probes http://127.0.0.1:8080/v1/models — no API key
```

Non-interactive equivalent:

```bash
hercules config set model.provider tenselerate
hercules config set model.base_url http://127.0.0.1:8080/v1
hercules config set model.default tenselerate
hercules doctor
```

Start TENSELERATE first (`llama-server --port 8080`).

`hercules doctor` fails the llama-server check only when this provider (or
`custom` pointed at the same URL) is the configured model. Otherwise it warns.
This is the Cooklabs default, not Ollama-only.

## Check CPU attention latency before selecting a build

From the Hercules checkout, point the offline check at the TENSELERATE
GQA benchmark's original reference and extended results.

```bash
python3 scripts/check_tenselerate.py /path/to/results/extended --gold /path/to/gold.json
```

Keep the native and UBSan manifests (`native.json`, `san.json`), their
`*-checks.json` files and both timing runs (`separate.json`, `separateB.json`)
together. The check verifies local binary, operator and driver hashes when
those files are present. It checks 60 reference cases per build, including 120
fallback calls, and compares matched outputs across all six binary orders.
It checks each timing run against the reference fingerprint for the twelve
group schedules, including warmups. Repeated executions of one schedule
must have the same output digest. Workspace size must stay constant for a
given input layout and row count across both runs. If either build reports
extra compiler flags or a focused build, both manifests must agree.

To reproduce the fingerprint, run the pinned graph for each layout, each
row count from one to three and each direction. Verify each 8,192-byte
output row against the corresponding hash in `gold.json`. Compute SHA-256
over each complete output, then concatenate the twelve raw 32-byte digests
in ascending order of layout name, row count and group sequence. SHA-256
of that concatenation gives `TIMED_OUTPUTS_SHA256`.

It discards the first four calls per process and recomputes median and
nearest-rank p95 times in nanoseconds from the raw measurements.
Wall time determines the exit status. Process CPU time appears alongside it
to help diagnose slow calls.
Run again with `--baseline off` to compare with the third binary. Confirm
which build that label represents in the benchmark's manifest.

- Exit 0 means the candidate (`native`) matched or beat the selected baseline
  (default `parent`) on both metrics in both runs for each one-, two- and
  three-row case.
- Exit 1 means a slowdown. Inspect `results[].regressions` in the JSON
  output and keep the reference build.
- Exit 2 means the evidence is missing, incompatible or inconsistent.

This check covers the measured CPU graphs only. GPU execution and long-context
serving need separate hardware tests. The command leaves provider settings
and the running server unchanged.

### Check a six-query build against both controls

Use the strict mode when qualifying the three-row implementation.

```bash
python3 scripts/check_tenselerate.py /path/to/results/extended --gold /path/to/gold.json --strict
```

This mode requires all 14 six-query trace hits. It checks the median and
nearest-rank p95 and p99 of wall time against both controls separately
in every case and both timing orders. Every regression identifies its
control and metric, such as `off.p99_ns`. Exit 1 means at least one
metric regressed. Exit 2 includes missing dispatch evidence. A build that
predates the six-query path can still use the single-baseline checks.
The report includes CPU times for diagnosis. It does not discard slow calls.
