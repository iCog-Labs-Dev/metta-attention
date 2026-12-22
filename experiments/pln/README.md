# PLN experiments

[baseline/](baseline/README.md) contains the PLN-only Smokes benchmark: cases, configurations, runners, metrics, and tests. See its README for setup, commands, and the seven-file baseline matrix output.

[forward/](forward/README.md) contains persistent forward reasoning with ECAN, with scheduled person-by-person or community-based stimulation and AF diffusion. It reuses the baseline cases and compares ordinary PLN, an ECAN shadow control, and attention-guided selection. See its README for the mapping, selection policy, controls, commands, and eight-file comparison output. The community comparison includes size-matched shuffled groups.

Generated data belongs in `experiments/output/pln/baseline/`, `experiments/output/pln/forward/person/`, or `experiments/output/pln/forward/community/` and is excluded from version control. Each run uses a new destination and preserves existing outputs. Forward sessions retain reasoning and attention state across batches; their matched controls use the same continuing-session policy.
