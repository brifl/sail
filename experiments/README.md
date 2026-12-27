# Experiments

Use this directory for controlled studies of capabilities that could help
an individual, group, or lineage persist. A contributor should be able to
understand a study on its own and tell whether it is proposed, underway,
completed, or independently replicated.

## Completed studies

- [What did Qwen notice in the original Lean proofs?](qwen-lean/README.md)
  tests naming and typography against controlled edits and a simple prediction rule.
- [Predicting the next Lean name](next-name/README.md) compares original
  spellings with invented replacements in the same proof context.
- [What survived the Riemann rewrites?](edition-links/README.md) traces
  renamed passages and tests retrieval across editions.

## An open question about replicators

A future line of work will explore replication in a separate branch of
[algo-evolve](https://github.com/brifl/algo-evolve). What can descendants
inherit that helps them persist under conditions their predecessors never
encountered?

One important distinction is who keeps the lineage going. A population
may continue because an experimenter selects and copies each generation.
In that case, useful traits may be inherited even though the experimenter
still manages reproduction. Both observations matter to SAIL.

## What makes a study useful to others?

- State the capability under study and what outcome would count against it.
- Identify what the environment, operator, and agent each supply. Describe
  the comparisons that help distinguish learned behavior from a fixed rule
  or a favorable starting condition.
- For completed work, record the relevant revisions, settings, seeds,
  model and dependency versions, compute resources, and [data sources](../datasets/README.md).
- Preserve failures and limits alongside measurements. Link the conclusions
  to the [catalog](../catalog/README.md) so others can challenge them.
