# Operator portfolio decisions

Community-contributed; not affiliated with, endorsed by, or sponsored by CoreWeave, Inc.

## Admission rule

A skill needs a distinct operator problem, explicit inputs and an actionable
output. A generic tutorial slot, static grade or file count does not establish
value. Supporting checks belong in an existing operator workflow when they do
not justify a separate trigger and acceptance contract. Per-skill issues remain
the source of acceptance status; this document records product decisions.

## 2026-11-30: retire the standalone hello-world slot

Decision authority: Jeremy Longshore's direction to focus the pack on GPU
operators rather than hello-world tutorials. Tracked in
[issue #15](https://github.com/jeremylongshore/unofficial-coreweave-operator-pack/issues/15).

`coreweave-hello-world` was a bounded GPU smoke-test guide with a shared cost
helper, not a dedicated diagnostic or evaluated operator tool. Its useful
deadline, GPU execution, memory-failure and cleanup checks fit inside inference
deployment preflight. A separate tutorial trigger duplicated that workflow and
created another acceptance ticket without a distinct operating outcome.

The maintained destination is the
[inference preflight reference](../skills/coreweave-core-workflow-a/references/operator-notes.md#optional-bounded-gpu-runtime-check).
The standalone skill and its duplicate shared-cost files are removed. The
read-only [workload-health skill](../skills/coreweave-workload-health/SKILL.md)
continues to review existing evidence without launching a Job. No replacement
hello-world entrypoint or forwarding skill is shipped.

That decision left 25 skills and 11 eval packages. The existing eval
packages and all account, cost and secret boundaries remain required. The gate
also refuses reintroducing the retired entrypoint at the same inventory count.
The dated 26-skill receipt remains historical evidence; it is not rewritten to
claim a new validation run. Marketplace synchronization and artifact publication
require their own evidence.

Close #15 as a retirement decision after the focused PR is merged and its checks
pass. Its proposed implementation acceptance is not being declared complete.
Reopen only for a concrete GPU operator problem that inference preflight and
verify-only health cannot cover, with a distinct output and negative acceptance
cases. A first-deploy tutorial alone does not warrant restoring the slot.

The remaining skills still require individual value and acceptance review. This
decision neither approves the other tutorial-shaped guides nor closes their
issues by association.

## 2026-11-30: consolidate staging and cost preflight

The maintained inventory is now 23 skills and 11 eval packages. Two supporting
guides overlapped existing operator outcomes; neither justified a separate
entrypoint or acceptance track. This implements the owner's direction to favor
useful GPU operations over a tutorial-slot taxonomy.

| Retired entrypoint | Preserved material and destination | Reason / issue |
| --- | --- | --- |
| `coreweave-local-dev-loop` | [Inference preflight: local-to-staging review](../skills/coreweave-core-workflow-a/references/operator-notes.md#local-to-staging-evidence-review) | Image/overlay review duplicates inference release preparation. Its read-only classification contradicted its apply example, and it lacked the shared cost gate. [#16](https://github.com/jeremylongshore/unofficial-coreweave-operator-pack/issues/16) |
| `coreweave-cost-tuning` | [GPU cost review: capacity, contracts and experiments](../skills/coreweave-gpu-cost-leak-hunter/references/capacity-review.md) | Contract and right-sizing review belongs with supplied cost findings. The guide promised a cost-review script it did not ship. [#27](https://github.com/jeremylongshore/unofficial-coreweave-operator-pack/issues/27) |

The staging material now sits inside the existing cost-gated inference workflow.
Cost review remains read-only; its shipped ranker accepts the existing finding
schema and does not authorize benchmarks, scaling or commitments. The cost-plan
agent preloads the retained cost operator and provisioning reviewer; its tools
are unchanged. The cost eval's obsolete sibling comparison is removed, while all
criteria and cases remain. No automatic alias, forwarding skill or new generic
helper replaces either guide.

Close #16 and #27 as consolidated/retired after their merged PR and required
checks are verified. This does not complete their old implementation acceptance
by assertion. Reopen only for a concrete missing operator outcome, distinct
inputs/outputs and negative acceptance that the maintained destinations cannot
cover. All other skill acceptance issues remain independent.
