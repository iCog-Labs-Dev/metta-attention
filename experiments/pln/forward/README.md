# ECAN–PLN forward stimulation

This experiment stimulates Smokes people individually or in scheduled groups. ECAN's attentional focus (AF) helps prioritize pending PLN statements. The controller carries reasoning and attention across batches. Evaluation questions are used to measure when answers appear.

The [forward inference report](REPORT.md) compares answer timing, evidence, reasoning work, and runtime across individual, friendship-group, and shuffled-group stimulation.

Focus replacement affects the comparison. On `fluid-main`, admitting a stronger atom can evict several entries tied at minimum STI and leave focus slots empty. [PR #260](https://github.com/iCog-Labs-Dev/metta-attention/pull/260) corrected this behavior on `main`. The experiment records the focus implementation's source hash with its results.

The default profile uses the existing attention bank and `AFImportanceDiffusionAgent`. The optional rent profile adds `AFRentCollectionAgent2` to the same batch loop.

## Run

Use the repository's PeTTa setup described in the [main README](../../../README.md). PeTTa normally sits beside `metta-attention`; `--petta /path/to/PeTTa` selects another checkout. The runner uses Python's standard library and PeTTa's Python bridge; it does not require SciPy or a fluid solver. `swipl` must be on PATH. The PLN file must match the version recorded by the baseline's `cases/provenance.json`; a mismatch fails before reasoning so that scheduler changes can be reviewed.

From the `metta-attention` root, run one Smokes session to check the setup:

```bash
python3 experiments/pln/forward/run_forward.py
```

Run the main comparison across PLN alone, ECAN shadow, and ECAN-guided selection:

```bash
python3 experiments/pln/forward/run_matrix.py
```

Run the paired rent comparison for 24 and 96 distractors in both person orders:

```bash
python3 experiments/pln/forward/run_matrix.py --config experiments/pln/forward/person/configs/rent_matrix.json
```

To see both friendship groups take a turn in a single ten-step run, use

```bash
python3 experiments/pln/forward/run_forward.py --config experiments/pln/forward/community/configs/smoke.json
```

To compare friendship groups, shuffled groups, and PLN alone, use

```bash
python3 experiments/pln/forward/run_matrix.py --config experiments/pln/forward/community/configs/matrix.json
```

Individual runs and matrices go to `experiments/output/pln/forward/person/`. Friendship-group and shuffled-group runs and matrices go to `experiments/output/pln/forward/community/`. The configuration selects the destination, even if you rename the config file. Single runs accept `--output-root` and `--run-id`; matrices accept `--output`. Existing destinations are refused. Generated data is ignored by Git.

Run tests:

```bash
python3 -m unittest discover -s experiments/pln/forward/tests -v
```

Tests use temporary directories. Set `PETTA_PATH` for a nondefault checkout. PeTTa-dependent tests are skipped when that checkout is absent, so check the test summary when validating an installation.

## Execution and files

| File | Responsibility and caller |
| --- | --- |
| `person/configs/smoke.json` | Settings for one guided session; read by `run_forward.py` |
| `person/configs/matrix.json` | Cases, budgets, orders, controls, and repetitions; read by `run_matrix.py` |
| `person/configs/rent_matrix.json` | Paired guided runs with rent on and off and a shared STI bank target |
| `community/configs/smoke.json`, `community/configs/matrix.json` | Single-run and matrix settings for group stimulation |
| `community/schedule.py` | Builds friendship and size-matched shuffled groups from the prepared case |
| `prepare_case.py` | Reuses the baseline case builder and records source hashes and the person-to-input-evidence index; called by `run_forward.execute()` |
| `run_forward.py` | Checks configuration and library version, prepares input and a local PLN adapter, launches PeTTa, validates its events, and writes CSV files |
| `experiment.metta` | Permanent PeTTa entry point; imports the generated case/configuration/PLN adapter, initializes ECAN parameters, and starts the controller |
| `controller.metta` | Selects pending statements, executes bounded PLN steps, and sequences continuing batches |
| `ecan.metta` | Registers the graph, checks rent if enabled, stimulates a person, runs diffusion, and reads attention values |
| `forward_state.py` | Python bookkeeping called from MeTTa: stable statement IDs, person membership, fixed schedule, evaluation, and structured output |
| `run_matrix.py` | Runs matched trials, checks repeatability and controls, collects compact output, and verifies it before cleaning its temporary workspace |
| `tests/` | Real PeTTa integration checks and checks for mapping, configuration, provenance, output validation, and preservation |

Both profiles use the forward runners, MeTTa controller, diffusion agent, PLN selector, and CSV writers in this directory. The individual profile schedules one member at a time. The community profile supplies a list of members for the same batch loop. The original `configs/` path still points to `person/configs/`.

The experiment disables the legacy `write_csv_wrapper` hook and records its own attention snapshots, so ECAN updates do not overwrite the existing experiment logger's files.

The baseline's `state_snapshot.prolog` is reused to copy and name variables without binding the live PLN state. This allows Python to identify a sentence consistently when PeTTa gives its variables different internal names. PLN reasoning, truth-value calculations, ECAN stimulation, diffusion, and selection remain in MeTTa; Python provides preparation, bookkeeping, and measurement.

### Generated input and the PLN adapter

`prepare_case()` writes `case.metta` containing `(kb)` and `knowledge.json` recording the exact case and membership index. `run_forward.py` writes `config.metta`, `settings.json`, and `adapted_pln.metta`, then passes their absolute paths to `experiment.metta`.

The adapter is a checked copy of PeTTa's bundled `lib/lib_pln.metta`. Two expressions change: the next-task selector calls `forwardSelectTask`, and the existing trace expression calls `forwardObserve`. The imported library in the PeTTa checkout is never edited. The adapter preserves inference rules, evidence overlap checks, truth-value formulas, and buffer pruning. Generated copies retain the original library text; source and adapted hashes are recorded.

`PLN.Derive` receives a one-selection budget inside each controller step. A batch runs up to `batch_size` such steps before attention is updated again. Calling the original derivation with the returned tasks and beliefs preserves pending work; the knowledge base is not reinserted. If the task queue empties, the run stops rather than inventing more work to finish a schedule.

## Connecting people to statements

Every distinct complete PLN sentence receives a ground ECAN atom such as `pln_stmt_9`. Its identity includes its logical term, strength/confidence, and evidence IDs. Two versions with different truth values or evidence are therefore distinct. Variable names are normalized within each sentence.

A person is connected directly to each statement whose logical term contains that exact person's symbol. For example:

```text
Anna <--> statement: Anna smokes
Anna <--> statement: Anna is friends with Bob <--> Bob
Anna <--> statement: Anna has hobby 1
```

These are ECAN adjacency connections, not additional PLN premises. The original friendship direction and truth values stay in PLN. Even a zero-strength friendship has person membership: membership describes the sentence's subject matter, not a positive claim that the friendship holds. Hobby distractors are deliberately connected by the same policy; expected relevance labels are never used to exclude them.

The direct adjacency avoids an extra intermediate link atom receiving the first diffusion transfer instead of the statement. A small integration test verifies this distinction with the real diffusion agent.

At each batch boundary, tasks and beliefs are registered and the adjacency space is refreshed. Previously registered statements and their attention remain, including statements no longer in the buffers. Derived statements become diffusion targets at the next boundary. General rules containing variables but no named person have no person edge; they remain available as premises and may be selected through exploration or fallback. Unseen statement IDs have zero importance until attention reaches them.

## Attention and task selection

The order is always:

1. Register statements from the continuing PLN state.
2. Check STI rent on attention carried over from earlier batches when rent is enabled.
3. Divide the batch stimulus equally among scheduled members and stimulate each through the attention bank.
4. Finish the configured AF diffusion rounds.
5. Record attention, then execute the bounded PLN batch.
6. Preserve state and advance the schedule.

Agents are not launched concurrently. They share attention values, funds, and focus membership, so changing their order can change the result. The controller runs each phase once before the next phase reads the state. `fluid-main` is the source branch; it does not mean the fluid solver is enabled.

This profile sets `TOPK=1.0` so all current AF sources can diffuse, and `HEBBIAN_MAX_ALLOCATION_PERCENTAGE=0.0` because no Hebbian links are used. Other bank/diffusion defaults come from `attention/AttentionParam.metta`, whose source hash is recorded.

For a single run, use `"rent_enabled": true` to check rent at each batch boundary. `sti_target` overrides the bank's STI target for that run. Its default, `null`, uses ECAN's target of 10,000. The bank starts with 100,000 STI, so the default visits in the matrix cannot spend enough STI to trigger rent. The rent matrix compares `rent_modes: [false, true]` at a shared target of 99,990. That target lets the first few stimuli create a shortfall. Both conditions receive the same configured stimulus, while the bank's wage mechanism can pay different amounts after rent. Use `actual_sti_added` to measure that effect.

The default schedule is Anna, Bob, Edward, Frank, Gary, Helen, repeated as necessary. Each receives one batch of five selections before the next person. Switching stops the previous person's recurring stimulus but does not erase their importance. The stimulus is 1 per batch; ECAN's wage mechanism determines the STI supplied. Record `actual_sti_added` rather than interpreting stimulus units as STI. The current defaults initially convert 1 stimulus into 20 STI.

### Friendship-group schedule

With `stimulation_unit` set to `friendship_group`, the runner builds an undirected graph from positive-strength friendship facts between named people in the initial case. Each connected component becomes one group. An isolated person gets a turn alone. This simple definition works for the two disconnected groups in Smokes. A graph connecting every person would yield a single group under this policy.

| Turn in the default order | Members | Requested stimulus per person |
| --- | --- | ---: |
| First | Anna, Bob, Edward, Frank | 0.25 |
| Second | Gary, Helen | 0.50 |

Gary's friendship statement about Frank has strength zero. It stays available to PLN and both people remain linked to that statement for diffusion. It contributes no edge to the graph used to choose groups. Distractor hobbies also remain available to PLN and diffusion.

With the supplied settings, the controller stimulates each member once in stable order, diffuses once, then gives PLN up to five selections. The existing `batches_per_person` setting specifies how many consecutive batches the scheduled person or group receives. A switch changes who receives fresh stimulus and preserves earlier reasoning and attention. Every batch requests 1.0 unit. The bank calculates wages at each payment, so actual STI can vary.

The group matrix uses the five baseline cases, a 100-selection limit, both group starting orders, and input-order seed 17. For each case and order it runs PLN alone, guided selection using the friendship groups, and guided selection with two shuffled partitions (seeds 17 and 41). Each shuffle preserves the group sizes and the slot in which each size is stimulated. Reversing the schedule reverses the same partition. The matrix has 40 cells and 200 trials including warm-ups and repetitions. Compare friendship and shuffled groups at the same starting order to test whether friendship membership helps. Two shuffles are controls for this small case and provide limited coverage of possible partitions.

An eligible focused statement must be both in ECAN's actual AF and have positive STI. This avoids treating a zero-STI AF entry as an attention recommendation. The experiment does not replace ECAN's focus maintenance with a global top-k sort.

For `ecan_guided`, four selection slots out of five prefer eligible focused pending statements, ordered by STI, then confidence, then their current buffer order. Every fifth cumulative slot selects the first pending statement outside that effective focus. If the required pool is empty, selection falls back to PLN's highest-confidence choice. A selection still scans the original belief buffer using PLN's rules. AF prioritizes pending tasks; it does not restrict every premise scan or assert a new fact.

| Condition | Attention phase | Next pending task |
| --- | --- | --- |
| `pln_only` | None | Original PLN confidence selector |
| `ecan_shadow` | Same stimulation and diffusion as guided | Original PLN confidence selector |
| `ecan_guided` | Same stimulation and diffusion as shadow | AF/STI preference with exploration and fallback |

PLN-only provides the reasoning reference. Shadow runs the same ECAN update as guided mode while choosing tasks by confidence, so it checks that attention updates alone preserve the PLN trace, final buffers, and answers. Comparing guided with PLN-only measures the full attention-guided selection policy, including its exploration slots.

## Cases, budgets, and repetitions

The same five baseline cases are reused: original Smokes; original plus two hobby rules; and those rules plus 6, 24, or 96 hobby facts. Those levels mean 1, 4, or 16 additional facts per person. They were selected before ECAN evaluation and are not tuned to favor this selector. Initial statement counts are 10, 12, 18, 36, and 108.

The default matrix contains 90 cells: 5 cases × 3 step limits (10, 100, 500) × 2 person orders × 3 conditions. It fixes input-order seed 17 and roomy buffers of 512 tasks and 1024 beliefs. Reverse person order checks dependence on who receives attention first. The baseline's hash ordering keeps the relative order of shared input facts unchanged as distractors are added. Small buffers and input-order seed 41 are additionally exercised by integration tests; they are not part of this default matrix.

To repeat a saved matrix configuration, save its `matrix.json` `specification` object as a JSON file and pass that file with `--config`.

Each cell has one detailed run, one warm-up, and three timed repetitions: 450 fresh PeTTa processes. State persists across batches within a process, not between repetitions. Detailed mode records before-step work counts and checks answer availability after every selection. Timing mode omits those expensive snapshots and per-step answer checks, but still records selections and attention. It is reduced instrumentation, not an uninstrumented production timing.

Warm-up output is retained but excluded from timing summaries. It reduces sensitivity to filesystem/import caches; it cannot preserve a process that is restarted for each trial. Report the median and range of the three timed runs. All repeats must match their observed run's selected statements, final buffers, final answers, and attention snapshots. Timing is machine-dependent and should be reproduced locally.

## Output and measurements

A single run preserves its generated inputs, settings, stdout/stderr, final state, statement registry, and five CSV tables for inspection. A matrix has eight compact files:

| File | What it records |
| --- | --- |
| `matrix.json` | Matrix specification, source hashes, environment, questions, execution profile, completion status, and temporary-workspace location |
| `summary.json` | Observed measurements and answers per cell; timing medians/ranges; repeatability, control, and compaction checks |
| `trials.jsonl` | One JSON record per trial: cell/phase/configuration, knowledge provenance, reasoning and attention fingerprints; observed runs also retain full final buffers and statement-ID mappings |
| `runs.csv` | One row per trial: condition/case/budget, status, total selections, remaining tasks/beliefs, dispatcher calls, batch count, rent settings and totals, timings, stop reason, and state/trace fingerprints |
| `query_results.csv` | Five answers per trial: availability, strength/confidence, evidence IDs, first-answer step in observed runs, and annotated-evidence coverage |
| `task_trace.csv` | Observed selections: cumulative step/batch/person, selected sentence and evidence, STI/AF status, selection reason, buffer sizes, dispatcher calls, and generated sentence counts |
| `batches.csv` | Observed batch boundaries, scheduled `members`, requested versus actual selections, attention-update time, and PLN-loop time. Join task rows by `run_id` and `batch` to identify the group |
| `attention.csv` | Observed attention snapshots after diffusion: per-atom STI/LTI and actual AF membership, supplied stimulus, actual STI supplied, bank funds before rent and after diffusion, STI reclaimed by rent, and registered-statement count |

Run IDs are unique within their output directory. Include the matrix directory when combining records from separate collections.

For group runs, `settings.json` (single run) and `trials.jsonl` (matrix) contain the full resolved schedule. In `attention.csv`, `stimulus_per_member` is the requested share and `actual_sti_added` is the total bank payment for the batch. Both values repeat on each atom row. The `person` column identifies a singleton turn and is empty for multi-person groups.

`attention.csv` repeats the rent paid for each atom row in the batch. Use one row per batch to total rent, or read `sti_rent_collected` from `runs.csv`.

For each warm-up and timed run, the matrix checks that the selected statement sequence, final task and belief buffers, final answers, and attention snapshots match the observed run. The compact output keeps run and answer rows for every trial and detailed traces for the observed trials. The collector rereads every compact table and trial record and checks row counts and hashes before removing its own temporary workspace. Incomplete or inconsistent matrices retain that workspace for diagnosis.

Use these measurements to assess the integration:

| Question | Fields and interpretation |
| --- | --- |
| Does an answer arrive sooner? | `query_results.first_answer_step` measures the first positive-confidence answer, not necessarily the final or reference answer; 0 means present in the input. Empty means not reached, or not measured in timing mode; distinguish using the trial's mode and answer availability |
| Are answers retained under tight budgets? | `answer_found`, `answer_strength`, `answer_confidence`, `answer_evidence_ids`; compare the same case/budget and a generous-budget PLN reference |
| Is less reasoning work needed? | `runs.selected_task_count` and `rule_attempt_count`, or prefix sums in `task_trace` up to a first answer |
| Is ECAN faster after its costs? | Timed `total_elapsed_ms`; also inspect `ecan_elapsed_ms` and `pln_elapsed_ms`. Fewer steps alone do not prove lower runtime |
| Does attention guide the intended work? | `task_trace.reason`, `sti`, `in_focus`, `person`, and `attention.csv`, joined to the statement registry |
| Are useful premises missed? | Compare annotated-evidence coverage with selected statements and final answer evidence, including missed/late answers and schedule direction |
| Does old attention persist or interfere? | Follow the same atom across attention snapshots and person switches; absence of forgetting makes this a persistence/interference experiment |

`task_trace.in_focus` reports eligibility (actual AF membership and positive STI), while `attention.in_focus` reports raw AF membership, which may include zero-STI atoms.

`rule_attempt_count` preserves the baseline's name and definition: it counts dispatcher invocations, not individual rule clauses or successful matches. Each selection makes two binary dispatches per belief with disjoint evidence and one unary dispatch. `derived_sentence_count` counts generated results before pruning; `new_unique_derived_sentence_count` counts distinct complete sentences not generated or initially present earlier in the session.

`relevant_facts_available` counts annotated evidence IDs available in the input knowledge, not necessarily still retained in the final belief buffer. `relevant_facts_selected` counts annotated evidence IDs carried by selected statements, including derived statements. It does not prove that a particular premise was matched in an inference. `relevant_facts_in_answer` counts annotated IDs in the selected answer's evidence stamp. These annotations describe sufficient paths, not all possible proofs. `verified_answer_status` remains `unknown`; agreement with PLN's generous-budget result is a benchmark comparison, not independent scientific ground truth. An unavailable Helen answer is not an assertion that Helen has no cancer.

Total runtime starts immediately before launching PeTTa and ends after parsing and validating its output. It includes imports, reasoning, attention, and remaining instrumentation, but excludes input preparation and CSV writing. ECAN phase time includes graph registration, the optional rent check, stimulation, and diffusion; it excludes serialization of the attention snapshot. PLN phase time includes selection and enabled observers. These phase times therefore need not add up to total elapsed time.

## Limits of this experiment

Person membership alone cannot distinguish Anna's relevant medical relationships from Anna's irrelevant hobbies. Diffusion may spread attention to both. General rules have no direct person anchor; focus is bounded; retained processed statements compete for importance; and premise scans remain unrestricted. Any of these can make guided reasoning slower or delay an answer. Report those outcomes alongside improvements.

The main comparison uses a five-step batch, one diffusion round, AF capacity 10, and one exploration slot in five. The results describe this configuration. Backward search, new-evidence injection, strict filtering, and Hebbian learning remain separate studies.
