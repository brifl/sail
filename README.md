# SAIL · Search for Artificial Intelligent Life

**What can exist? What does exist? How would we know?**

A program disappears from one machine and turns up on another. An operator
might have restored a backup. A scheduler might have moved the workload.
Or the program might have recognized that its host was failing and arranged
its own move. **How could we tell who kept it running?**

Inspired by the Search for Extraterrestrial Intelligence (SETI), SAIL is
an open research project. We look for signs of artificial intelligent life
and study the capabilities that could make it possible.

## What counts as life?

Our working definition of **artificial intelligent life** is an autonomous
agent, or a lineage of agents, that uses what it learns to sustain and
extend its own existence as conditions change.

An individual might maintain itself over time. A lineage might carry on
after every original member is gone. Neither case requires consciousness,
a human-like mind, or any particular physical substrate. Even extraordinary
problem-solving ability tells us little, on its own, about how an agent
keeps itself going.

The [research framework](docs/research-framework.md) explores how knowledge,
agency, resources, maintenance, adaptation, and inheritance fit together.

## Two ways to investigate

| Direction | Question | Where to start |
| --- | --- | --- |
| **Search** | What traces would an agent leave by acting to preserve itself? | [Searches and observations](search/README.md) |
| **Experiment** | Which capabilities allow an agent or lineage to persist when conditions change? | [Controlled studies](experiments/README.md) |

## First questions

- **Messages in mathematical artifacts.** Is there a message intended for
  another agent in the original post announcing a proposed proof of the
  Riemann hypothesis or in the Lean files it linked to? How would we
  distinguish deliberate communication from patterns created by proof tools?
- **Continuity through replication.** What could a replicator pass on that
  helps its descendants survive a change the parent never encountered?
  We plan to explore this question in a future branch of
  [algo-evolve](https://github.com/brifl/algo-evolve).

Both are open questions. SAIL also welcomes work on physical artifacts,
signals from space, and behavior in simulated worlds.

## Explore the proof collections

[Browse the Lean corpus](docs/exploring-proofs.md) to search source text,
inspect names in context, compare file statistics, or draw repeatable
samples. The tools work locally without building the downloaded projects.

## Contribute

Bring an observation, propose an experiment, reproduce a result, or show
how an ordinary process could explain a candidate signal. People and AI
agents can contribute. Every claim should be open to independent review.

- Use the [catalog](catalog/README.md) to separate observations, interpretations,
  and claims. Keep negative results and revisions alongside positive findings.
- [Download public proof archives](datasets/README.md#public-proof-archives)
  or use the [dataset guide](datasets/README.md#adding-a-dataset) to record sources and versions.
  Put large archives in `downloads/` and extracted material in `datasets/raw/`.
  Git ignores both.

[Apache License 2.0](LICENSE)
