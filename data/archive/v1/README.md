# v1 demo run (archived)

These are the real v1 closed-loop artifacts from 2026-12-05 (three questions on
mainnet netuid 64, bootstrap hotkeys, real snapshots). They use the v1 question
schema and the v1 `data/` layout, so they are kept here instead of
`data/questions/`, which now holds the v2 questions.

Reproduce the v1 verification from the repository root:

```sh
PYTHONPATH=src python -m taotell.mechanism.cli --data data/archive/v1 verify --all
```

The snapshot files stay in `data/snapshots/` because each v1 resolution records
that path verbatim; moving them would break the recorded sha256/path pair.
