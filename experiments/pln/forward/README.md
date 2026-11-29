# PLN forward inference with ECAN stimulation

This directory contains the first building block for the forward ECAN–PLN experiment: state-preserving PLN batches. ECAN stimulation, attention-based selection, and the scheduling controller are not implemented yet. The completed PLN-only benchmark remains in [baseline/](../baseline/README.md).

## State-preserving batches

Import PeTTa's bundled PLN library, the prepared knowledge, and `batches.metta` in the same interpreter. `Forward.Start` initializes the task and belief pair once. `Forward.Batch` accepts that pair and returns the updated pair; pass its result into the next batch.

```metta
!(let $initial (Forward.Start (kb))
   (let $afterFirst (Forward.Batch $initial 5 10 100)
      (Forward.Batch $afterFirst 5 10 100)))
```

The two calls allow up to five task selections each, using task and belief limits of 10 and 100. These are illustrative values. `Forward.Batches` applies a tuple of budgets in sequence, for example `(Forward.Batches (Forward.Start (kb)) (5 5) 10 100)`. An empty budget tuple returns the initial state; zero permits no selections; an empty task queue performs no further reasoning. Callers must supply nonnegative integer budgets and valid PLN buffer limits (at least two).

These helpers use the original PLN selection policy. The underlying `SELECTED` trace numbers restart at one in each batch; a future controller must record batch IDs and cumulative actual selections separately. Do not pass this combined trace to the baseline parser, which expects one uninterrupted sequence. Budget totals are limits, not counts of completed work.

Run the integration check from the repository root:

```bash
python3 -m unittest discover -s experiments/pln/forward/tests -v
```

Set `PETTA_PATH` for a checkout other than the sibling `PeTTa`. Checks compare selected statements, complete final buffers, and all five answers against uninterrupted PLN, including zero budgets, queue exhaustion, distractors, and small buffers. They use temporary files and do not write experiment outputs.

## Preparing the knowledge

Use the same case IDs and distractor recipe as the baseline. From the repository root:

```bash
python3 experiments/pln/forward/prepare_case.py --case-id smokes_noise_24 --order-seed 17 --output experiments/output/pln/forward/prepared_noise24_order17
```

Choose a new output directory for each preparation. Existing directories are refused. This command prepares input only; it does not launch PLN or ECAN.

| Generated file | Purpose |
| --- | --- |
| `case.metta` | The exact baseline-generated knowledge, ready to import into PeTTa |
| `knowledge.json` | Case counts, input order seed, source and generated-file hashes, and the person-to-input-evidence index |

The five cases remain original Smokes, rules-only, and 6/24/96 distractor facts. The latter add 1/4/16 hobby facts per person, plus the same two hobby inference rules. No new distractor levels or truth values are introduced.

The index records exact occurrences of person symbols inside input logical terms. Anna initially maps to evidence IDs 3, 4, 5, and 9, plus her hobby facts in augmented cases. A friendship statement can belong to both people. General rules using variables have no named person and are listed separately; they are still present in `case.metta`. Zero-strength statements are also retained: this index describes occurrence, not positive friendship or community membership.

This index is preparation for the attention mapping. It neither builds ECAN links nor assigns attention scores. The controller will need to map derived statements as reasoning proceeds and define how general rules participate. Evaluation questions and relevant-evidence annotations are not read by the preparer.

## First experiment

Start by stimulating one Smokes person at a time in a continuing reasoning session. Keep the session's state when switching to the next person. This makes the attention changes easier to inspect before extending the experiment to communities selected from the friendship graph.

Individual stimulation checks the integration. It does not establish whether stimulating communities is better than stimulating random groups.

The schedule must be fixed before the run and must not consult evaluation answers or relevant-evidence annotations. Switch after the configured number of batches, rather than after a successful answer or a confidence increase.

## Execution structure

1. Prepare the selected Smokes case and initialize PLN tasks and beliefs once.
2. Build the mapping between people, PLN statements, and the connections ECAN uses for spreading attention.
3. Select the scheduled person and supply that batch's stimulus through the attention bank.
4. Run the configured attention updates, initially excluding forgetting, and record the resulting attention and attentional focus (AF).
5. Run a bounded PLN batch, giving focused pending statements priority while retaining opportunities outside AF.
6. Keep the updated state and repeat. At the scheduled boundary, stop the previous person's recurring stimulus and start stimulating the next person.

A batch is a bounded number of PLN task selections between attention updates. One selection may trigger multiple inference attempts and conclusions. Batch sizes and the number of batches per person still need to be chosen.

Switching people stops recurring stimulation; it does not erase existing importance. Newly derived statements must also be included in the documented attention mapping as reasoning continues.

| State | What happens between batches and person switches |
| --- | --- |
| Pending PLN tasks | Continue with the remaining and newly generated tasks |
| PLN beliefs | Retain premises and conclusions, subject to the configured buffer policy |
| Evidence stamps and truth values | Preserve PLN's evidence handling and truth-value calculations |
| ECAN attention values | Carry forward importance rather than resetting it |
| Learned attention associations | Preserve any associations created by the configured agents |

Do not call the baseline's fresh-process runner for each batch: doing so would lose the continuing session. A separate trial may start fresh, but batches within that trial share state.

## Attention and inference

ECAN influences the order in which PLN examines pending statements. PLN's inference rules, truth-value formulas, and evidence checks remain responsible for deriving conclusions. Attention is not additional evidence.

The exact selection policy is still to be defined. The initial design prioritizes focused tasks and retains exploration outside AF. It does not require discarding belief premises outside AF. Strict filtering is a separate comparison.

Person attention alone does not guarantee relevance. Anna's smoking statements and hobby distractors both mention Anna. The mapping must not use evaluation labels to favor the expected evidence; record whether irrelevant statements also receive attention and computation.

## File and data boundaries

Keep the new controller, attention mapping, task-selection policy, experiment configurations, and their tests under `experiments/pln/forward/` as they are implemented. Prefer MeTTa for reasoning and attention control, with Python for launching experiments and collecting records where needed.

Reuse the existing [cases](../baseline/cases/) and [metric definitions](../baseline/schemas/metrics.json) for matched comparisons. Add new scenarios here when the baseline cases do not cover the experiment. Keep PeTTa's source library unchanged on disk and document any experiment-specific adaptation.

Generated runs will belong in `experiments/output/pln/forward/<run_id>/`, already covered by the PLN output ignore rule. No generated output is part of this structural change.

## Implementation sequence

1. Add bounded PLN batches that preserve state. Check the same task order, final buffers, and answers against uninterrupted PLN at the same total task-selection budget, with attention disabled.
2. Add the person-to-statement mapping and inspect stimulation, importance changes, and AF membership before allowing attention to change task selection.
3. Add the documented selection policy and a persistent controller for the person schedule. Record batch and switch boundaries alongside reasoning and attention traces.
4. Compare the integrated run with a matching PLN-only continuing session, including increasing distractors and ECAN overhead in runtime measurements.
5. Extend to friendship communities and equal-budget random groups. Define grouping and the treatment of zero-strength friendship statements explicitly while preserving PLN relationship direction.

Backward-informed stimulation and fluid-guidance comparisons follow separately. The current PeTTa `PLN.Query` does not supply the backward search required for that configuration.

## Decisions before the first runnable experiment

- Person order, total selection budget, selections per batch, and batches per person.
- Stimulus budget, initial attention settings, selected agents, and their execution order.
- The person-to-statement mapping, including general rules and newly derived statements.
- How AF and STI influence task selection, tie-breaking, and exploration outside AF.
- Buffer limits and records needed to compare retained state, useful evidence, first-answer steps, inference effort, and runtime.

Record these choices in versioned configurations when they are settled. Do not interpret example values from discussion as fixed experimental settings.
