# Scan Progress Watchdog

An archive operator can tell whether a scan worker is offline, idle, running,
or stalled. In the synthetic demo, the worker recently sent a heartbeat and
reported page 12 again. The report shows `stalled` because the job has gone
30 seconds without advancing.

[Run and verify the demo](#run-and-verify-the-demo).

## Run and verify the demo

Use CPython 3.12.x and a POSIX shell with `mktemp` and `diff`. The demo and
tests were verified on Linux with CPython 3.12.3. From the repository root,
install the zipapp and run it from a separate directory.

```sh
project=$(pwd)
demo_dir=$(mktemp -d)
tool="$demo_dir/scan-progress-watchdog"
python3.12 -B -m zipapp src -p '/usr/bin/env python3.12' -o "$tool"
cd "$demo_dir"
"$tool" "$project/examples/worker.json" | diff -u "$project/examples/expected.json" -
cd "$project"
python3.12 -B -m unittest discover -s tests -v
```

The comparison produces no output when the report matches. The worker's
heartbeat is 5 seconds old. Its last progress was 30 seconds ago.

## Why heartbeat and page progress have separate clocks

A heartbeat alone can make a stalled job look healthy. The
[watchdog](src/watchdog.py) replays each event once and updates progress at
job start or when the page number increases. A missing heartbeat or one
older than the age limit yields `offline` first. With a fresh heartbeat,
an active job stalls when its progress reaches the configured age limit.
A worker without an active job is `idle`. The [CLI tests](tests/test_cli.py)
check all four diagnoses and both time boundaries.

Provide an [event stream](examples/worker.json) in nondecreasing order with
times in whole seconds. A `start` event names the job. A `page` event reports
the current page count, starting from zero. A `finish` event clears the job.
A `heartbeat` may arrive while the worker is in any of those states.
