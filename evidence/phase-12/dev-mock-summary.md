# FocusWitness evaluation

Mode **mock**. Split **dev**.
Schedule **8/8** finished. Seed 17.

| Arm | Target accuracy | Positive recall | False witnesses | Correct ambiguity | Portable exports | Requests |
|---|---:|---:|---:|---:|---:|---:|
| A | 2/2 | 1/1 | 0/1 | 0/0 | 1/1 | 0 |
| B | 2/2 | 1/1 | 0/1 | 0/0 | 1/1 | 2 |
| C | 2/2 | 1/1 | 0/1 | 0/0 | 1/1 | 10 |

## Attempt outcomes

| Case | Arm | Rep | Layout | Expected | Actual | Reason |
|---|---|---:|---|---|---|---|
| dev-01 | A | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| dev-01 | B | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| dev-01 | C | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| dev-01 | A | 2 | reordered | WITNESSED | WITNESSED | candidate-only-failure |
| dev-02 | A | 1 | original | NO_MISMATCH | NO_MISMATCH | both-pass |
| dev-02 | C | 1 | original | NO_MISMATCH | NO_MISMATCH | both-pass |
| dev-02 | B | 1 | original | NO_MISMATCH | NO_MISMATCH | both-pass |
| dev-02 | A | 2 | reordered | NO_MISMATCH | NO_MISMATCH | both-pass |
