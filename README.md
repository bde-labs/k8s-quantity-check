Kubernetes accepts a memory quantity such as 0.1Gi and later prints it as a count of millibytes.

[![Checks](https://github.com/bde-labs/k8s-quantity-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/k8s-quantity-check/actions/workflows/checks.yml) Python 3.9+ · zero dependencies · MIT

## 30-second quickstart

```sh
uvx --from git+https://github.com/bde-labs/k8s-quantity-check k8s-quantity-check samples/traps.txt
pipx install git+https://github.com/bde-labs/k8s-quantity-check
python3 -B -m k8s_quantity_check samples/traps.txt
```

```sh
python3 -B -m k8s_quantity_check samples/traps.txt
```

```text
record 1
field "memory"
value "0.1Gi"
exact 107374182.4
fraction 536870912/5
canonical "107374182400m"
format BinarySI
finding sub-byte not a whole number of bytes; write Mi or M
finding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi

record 2
field "memory"
value "128M"
exact 128000000
fraction 128000000/1
canonical "128M"
format DecimalSI
finding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi

record 3
field "memory"
value "128Mi"
exact 134217728
fraction 134217728/1
canonical "128Mi"
format BinarySI
finding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi

record 4
field "memory"
value "128m"
exact 0.128
fraction 16/125
canonical "128m"
format DecimalSI
finding sub-byte not a whole number of bytes; write Mi or M
finding millibyte suffix m means millibytes; write Mi or M
finding unit-mix decimal and binary suffixes on one field; M is 4.6326% smaller than Mi

record 5
field "cpu"
value "1ki"
error suffix
finding suffix quantity suffix is not allowed

findings 8
```

## What it checks

Read a saved file of `field=value` lines or a JSON array of objects with string `field` and `value` keys. The tool reports exact values, canonical spelling, rounding, binary caps, fractional bytes, millibytes, and mixed decimal and binary units. Use `--json` for JSON output. Exit status is 0 for no findings, 1 for findings, and 2 for unreadable input or bad arguments.

## Scope and non-goals

Behaviour matches apimachinery commit `727a0c22007eaa9dc03957664aed3b4230fcdea5` (2026-11-10) for values inside 4096 characters and an exponent absolute value of 4096. The tool reads strings, not a cluster. It does not decide what a workload needs. Samples are synthetic. YAML, Helm, quantity arithmetic, and sizing advice are out of scope.

## Contributing

Issues, fixtures, and pull requests are welcome. Run `bash check` before submitting changes.
