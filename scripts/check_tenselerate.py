"""Offline preflight for TENSELERATE's extended CPU GQA benchmark."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import re
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.performance_analytics import p95_latency  # noqa: E402

GOLD_SHA256 = "bfd5ee6352b317757918a26431d356132c9d6ceea99e46ffbff54eabc9ccb5c6"
# One raw output digest per distinct (case, rows, sequence), in sorted key order.
# Both directions include four warmups. Replay each graph and verify each 8192-byte
# output row against gold.json before deriving a new fingerprint.
TIMED_OUTPUTS_SHA256 = "04c297472b94075348eca4a4d95e3e3a5331cc3aab74a984b58eaf57c98f7d30"
ARMS = ("parent", "off", "native")
GROUPS = {"stable": "012", "boundary": "0123"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(root, name):
    return json.loads((root / f"{name}.json").read_bytes())


def check_outputs(root, gold):
    data = gold.read_bytes()
    require(sha256(data).hexdigest() == GOLD_SHA256, "unrecognized reference")
    tests = json.loads(data)["arms"]["master"]["tests"]
    native, san = read(root, "native"), read(root, "san")
    for arm, build in (("native", native), ("san", san)):
        for key, suffix in (("cpp", ".cpp"), ("driver", "-graph.cpp"), ("binary", "")):
            require(re.fullmatch("[0-9a-f]{64}", build[key]), f"invalid {key} hash")
            artifact = root / f"{arm}{suffix}"
            if artifact.is_file():
                require(sha256(artifact.read_bytes()).hexdigest() == build[key],
                        f"mismatched {artifact.name}")
    for key in ("cpp", "driver", "compiler", "cpu"):
        require(native[key] == san[key], f"build mismatch in {key}")
    for key in ("extra_flags", "focused"):
        if key in native or key in san:
            require(key in native and key in san and native[key] == san[key], f"build mismatch in {key}")
    require(san["binary"] != native["binary"], "same binary for both builds")
    trace_flags = ["-DTENSELERATE_DENSE_TRACE", "-fsanitize=undefined", "-fno-sanitize-recover=all"]
    require(san["options"] == native["options"] + trace_flags, "unexpected UBSan flags")

    for arm in ("native", "san"):
        report = read(root, f"{arm}-checks")
        checks = report["checks"]
        require(len(checks) == len(tests), f"incomplete {arm} checks")
        counts = Counter()
        for test, got in zip(tests, checks):
            args = [test[k] for k in ("threads", "first", "rows", "order")]
            nth, _, rows, order = args
            label = f"{arm} {test['case']} {args}"
            require(got["case"] == test["case"] and got["args"] == args, label)
            require(got["digest"] == test["expected_sha256"], f"output mismatch in {label}")
            hits = test["dispatch"]
            counts.update(calls=len(order), words=len(order) * rows * 2048,
                          eligible=hits, reference_fallback=len(order) - hits)
            if arm == "san":
                trace = got["trace"]
                expected = {"dense": hits} if hits else {}
                if nth == 1 and rows < 3:
                    expected["gqa4"] = rows * hits
                elif rows == 3 and nth in (1, 4):
                    expected["dense_width"] = hits
                    if nth == 1 and "gqa6" in trace:
                        expected["gqa6"] = hits
                if rows == 2 and nth == 4:
                    expected["local_parts"] = hits
                require(trace == expected, f"unexpected dispatch or fallback in {label}")
                counts.update(trace)
        require(dict(counts) == report["counts"], f"count mismatch in {arm}")
    require(counts["gqa4"] == 86 and counts["gqa6"] in (0, 14), "inconsistent GQA dispatch")
    return native["binary"], counts


def summarize(samples, strict=False):
    values = {}
    for arm, times in samples.items():
        stats = {"median_ns": median(times), "p95_ns": p95_latency(times)}
        if strict:
            rank = (99 * len(times) + 99) // 100
            stats["p99_ns"] = sorted(times)[rank - 1]
        values[arm] = stats
    return values


def measure(report, reverse, baseline, strict=False, workspaces=None):
    """Pair identical work across binaries. Keep each case and run separate."""
    if workspaces is None:
        workspaces = {}
    outputs = {}
    results = []
    blocks = defaultdict(list)
    for run in report["runs"]:
        require(type(run["n"]) is int and type(run["block"]) is int, "invalid block key")
        blocks[run["case"], run["n"], run["block"]].append(run)
    orders = list(permutations(ARMS))
    require(len(blocks) == len(GROUPS) * 3 * len(orders), "incomplete timing matrix")
    for case, groups in GROUPS.items():
        for rows in (1, 2, 3):
            samples = {"wall": defaultdict(list), "cpu": defaultdict(list)}
            for block, order in enumerate(orders):
                runs = blocks[case, rows, block]
                label = f"{case} rows={rows} block={block}"
                expected = order[::-1] if reverse else order
                require(tuple(r["arm"] for r in runs) == expected, f"arm order in {label}")
                seq, digest, workspace = (runs[0][k] for k in ("seq", "digest", "workspace"))
                require(re.fullmatch("[0-9a-f]{64}", digest), f"invalid digest in {label}")
                require(type(workspace) is int and workspace > 0, f"invalid workspace in {label}")
                # The B runner flips groups before each row width, then both runs
                # alternate the direction on odd blocks.
                order_flipped = (reverse and rows % 2 == 1) != (block % 2 == 1)
                keys = groups[::-1] if order_flipped else groups
                require(seq == (keys * 2)[:4] + keys * 14, f"group coverage in {label}")
                require(workspaces.setdefault((case, rows), workspace) == workspace,
                        f"workspace changed in {label}")
                require(outputs.setdefault((case, rows, seq), digest) == digest,
                        f"output changed on repeated schedule in {label}")
                for run in runs:
                    require(type(run["workspace"]) is int, f"invalid workspace in {label}")
                    require((run["seq"], run["digest"], run["workspace"]) == (seq, digest, workspace),
                            f"unmatched work or output in {label}")
                    for key, by_arm in samples.items():
                        times = run[key]
                        require(len(times) == len(seq) and all(type(t) is int and t > 0 for t in times),
                                f"invalid {key} timings in {label}")
                        by_arm[run["arm"]].extend(times[4:])
            wall = summarize(samples["wall"], strict)
            comparisons = ("parent", "off") if strict else (baseline,)
            regressions = [
                f"{arm}.{key}" if strict else key
                for arm in comparisons for key, value in wall[arm].items()
                if wall["native"][key] > value
            ]
            results.append(dict(run="B" if reverse else "A", case=case, rows=rows,
                                samples_per_arm=len(samples["wall"][comparisons[0]]), wall=wall,
                                cpu=summarize(samples["cpu"], strict), regressions=regressions))
    fingerprint = sha256(b"".join(bytes.fromhex(outputs[k]) for k in sorted(outputs))).hexdigest()
    require(fingerprint == TIMED_OUTPUTS_SHA256, "timed outputs differ from reference schedules")
    yield from results


def check(root, gold, baseline, strict=False):
    binary, counts = check_outputs(root, gold)
    if strict:
        require(counts["gqa6"] == 14, "missing three-row six-query dispatch coverage")
    a, b = read(root, "separate"), read(root, "separateB")
    builds = a["executables"]
    require(builds == b["executables"] and builds["native"] == binary, "timing build mismatch")
    require(set(builds) == set(ARMS) and len(set(builds.values())) == len(ARMS)
            and all(re.fullmatch("[0-9a-f]{64}", h) for h in builds.values()), "invalid binaries")
    require(type(a["core"]) is int and a["core"] >= 0 and a["core"] == b["core"], "core mismatch")
    workspaces = {}
    results = [*measure(a, False, baseline, strict, workspaces),
               *measure(b, True, baseline, strict, workspaces)]
    passed = not any(result["regressions"] for result in results)
    return dict(cpu_gqa_passed=passed, baseline="both" if strict else baseline, executables=builds, core=a["core"],
                sanitizer_counts=counts, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extended", type=Path, help="extended result directory")
    parser.add_argument("--gold", type=Path, required=True, help="GQA reference gold.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--strict", action="store_true",
                      help="require six-query coverage and compare median, p95 and p99 to both controls")
    mode.add_argument("--baseline", choices=["parent", "off"], default="parent",
                        help="compare native with the selected binary (default: parent)")
    args = parser.parse_args()
    try:
        report = check(args.extended, args.gold, args.baseline, args.strict)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        parser.error(f"incomplete or invalid benchmark evidence: {exc}")
    print(json.dumps(report, indent=2))
    return 0 if report["cpu_gqa_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
