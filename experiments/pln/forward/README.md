# PLN forward inference with ECAN stimulation

This directory is reserved for the forward ECAN–PLN experiment. The current change documents its scope and execution structure; no runnable integration, controller, or new measurements are included yet. The completed PLN-only benchmark remains in [baseline/](../baseline/README.md).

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
