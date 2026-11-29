# PLN experiments

[baseline/](baseline/README.md) contains the PLN-only Smokes benchmark: cases, configurations, runners, metrics, and tests. See its README for setup, run commands, and the seven-file matrix output format.

[forward/](forward/README.md) describes the next experiment: persistent forward reasoning with ECAN stimulation, starting with one person at a time before testing scheduled communities. State-preserving PLN batch helpers are available; the controller and attention integration are not implemented yet.

Generated baseline output belongs in `experiments/output/pln/baseline/`; future forward-experiment output belongs in `experiments/output/pln/forward/`. The parent output directory's `.gitignore` excludes generated data from version control.

The forward experiment will reuse the baseline's evaluation cases and metric definitions. Continuing sessions require matching PLN-only controls with the same state-retention policy; the existing baseline matrix uses fresh states.
