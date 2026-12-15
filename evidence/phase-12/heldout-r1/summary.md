# FocusWitness evaluation

Mode **live**. Split **heldout**.
Schedule **24/24** finished. Seed 17.

| Arm | Target accuracy | Positive recall | False witnesses | Correct ambiguity | Portable exports | Requests |
|---|---:|---:|---:|---:|---:|---:|
| A | 3/5 | 2/3 | 0/3 | 1/1 | 2/2 | 0 |
| B | 1/5 | 1/3 | 0/3 | 0/1 | 1/1 | 2 |
| C | 2/5 | 0/3 | 0/3 | 0/1 | 0/0 | 12 |

## Attempt outcomes

| Case | Arm | Rep | Layout | Expected | Actual | Reason |
|---|---|---:|---|---|---|---|
| h1-wrong-row | A | 1 | original | WITNESSED | error | integrity-error |
| h1-wrong-row | B | 1 | original | WITNESSED | error | integrity-error |
| h1-wrong-row | C | 1 | original | WITNESSED | error | integrity-error |
| h1-wrong-row | A | 2 | reordered | WITNESSED | error | integrity-error |
| h6-unreachable | A | 1 | original | INCONCLUSIVE | error | interrupted |
| h6-unreachable | C | 1 | original | INCONCLUSIVE | INCONCLUSIVE | timeout |
| h6-unreachable | B | 1 | original | INCONCLUSIVE | error | timeout |
| h6-unreachable | A | 2 | reordered | INCONCLUSIVE | INCONCLUSIVE | dialog-not-open |
| h2-alt-dismiss | A | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| h2-alt-dismiss | B | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| h2-alt-dismiss | C | 1 | original | WITNESSED | INCONCLUSIVE | provider-unavailable |
| h2-alt-dismiss | A | 2 | reordered | WITNESSED | WITNESSED | candidate-only-failure |
| h3-group-context | A | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| h3-group-context | C | 1 | original | WITNESSED | INCONCLUSIVE | timeout |
| h3-group-context | B | 1 | original | WITNESSED | error | timeout |
| h3-group-context | A | 2 | reordered | WITNESSED | WITNESSED | candidate-only-failure |
| h4-clean-crowded | A | 1 | original | NO_MISMATCH | NO_MISMATCH | both-pass |
| h4-clean-crowded | B | 1 | original | NO_MISMATCH | error | provider-unavailable |
| h4-clean-crowded | C | 1 | original | NO_MISMATCH | INCONCLUSIVE | provider-unavailable |
| h4-clean-crowded | A | 2 | reordered | NO_MISMATCH | NO_MISMATCH | both-pass |
| h5-ambiguous-dup | A | 1 | original | NEEDS_CLARIFICATION | NEEDS_CLARIFICATION | ambiguous-subject |
| h5-ambiguous-dup | C | 1 | original | NEEDS_CLARIFICATION | INCONCLUSIVE | provider-unavailable |
| h5-ambiguous-dup | B | 1 | original | NEEDS_CLARIFICATION | error | timeout |
| h5-ambiguous-dup | A | 2 | reordered | NEEDS_CLARIFICATION | NEEDS_CLARIFICATION | ambiguous-subject |
