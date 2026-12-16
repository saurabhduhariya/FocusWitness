# FocusWitness evaluation

Mode **live**. Split **dev**.
Schedule **2/2** finished. Seed 17.

| Arm | Target accuracy | Positive recall | False witnesses | Correct ambiguity | Portable exports | Requests |
|---|---:|---:|---:|---:|---:|---:|
| B | 1/1 | 1/1 | 0/0 | 0/0 | 1/1 | 1 |
| C | 1/1 | 1/1 | 0/0 | 0/0 | 1/1 | 5 |

## Attempt outcomes

| Case | Arm | Rep | Layout | Expected | Actual | Reason |
|---|---|---:|---|---|---|---|
| dev-01 | B | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
| dev-01 | C | 1 | original | WITNESSED | WITNESSED | candidate-only-failure |
