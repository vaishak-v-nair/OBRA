# Proposed first genuine agent delivery

**Not executed. Separate paid-call approval is required.** Local configuration was inspected offline: the existing explicit model is `gemini-3.8-flash`, and a credential is present. No value was printed, copied into this worktree or rotated. Presence does not prove provider availability, quota or a successful model call.

## Useful deliverable

A Python 3.12 standard-library **CSV expense summary CLI**. Read a CSV from stdin with exactly the header `category,amount`. Aggregate amounts by category using `Decimal`, accept positive/negative finite amounts with exactly two decimal places, sort categories lexicographically and print `category,total` rows with two decimal places and no output header. Header-only input produces empty output. Invalid headers, empty categories, malformed amounts or malformed rows produce no stdout and exit 2. README explains usage and the validation rules.

The task is compatible with the implemented isolated CLI profile: no dependencies, network, repository checkout, shell commands, secrets or external side effects. It is a small useful artifact, not a claim of arbitrary software delivery.

## Independent approved checks

| Check | stdin | stdout | Exit |
|---|---|---|---|
| Group and sort | `category,amount\nTravel,10.00\nFood,2.50\nFood,3.00\n` | `Food,5.50\nTravel,10.00\n` | 0 |
| Empty data | `category,amount\n` | empty | 0 |
| Negative amount | `category,amount\nFood,-1.25\nFood,2.50\n` | `Food,1.25\n` | 0 |
| Invalid amount | `category,amount\nFood,not-a-number\n` | empty | 2 |

These checks are selected acceptance examples; a pass does not establish comprehensive correctness or production readiness.

## Proposed authorization boundary

1. Prepare a new isolated demonstration project with a clearly labeled human-authored PRD/Architecture/task for this exact CLI. Approve those snapshots and the exact delivery contract through the real authenticated UI. Do not misrepresent authored planning fixtures as PM/Architect model evidence.
2. Provision one project-scoped capacity-one implementation worker into a new private credential file outside the repository. Retain current credentials unchanged. Use the existing model credential only in the operator process environment, without logging/persisting its value.
3. Run **one** `scripts.implementation_worker run-once --spec <exact approved UUID> --credential-file <new private file> --allow-paid` using `ORBA_IMPLEMENTATION_MODEL=gemini-3.8-flash` and the reviewed task above. Maximum one SDK request, 6,000 output tokens, 45-second provider envelope, zero retries/continuations/model fallback. A failed or unknown request ends the allowance, even if usage was incurred.
4. Observe actual sandbox materialization, independent case execution, SQL attempt/artifact records, authenticated UI and ZIP download/reload. Retain failures exactly. If no genuine valid response/artifact is produced, report that outcome; no controlled code substitution is permitted.
5. Revoke/remove only the newly created demonstration worker credential after its observation interval and retain a chronological teardown receipt. No current account/session/model credential rotation, original-user data mutation, Git commit/push or external deployment.

This proposal authorizes nothing by itself. A genuine successful run would prove this bounded agent/QA/artifact workflow only. External private-alpha acceptance and deployment remain separate decisions with applicable release checks.
