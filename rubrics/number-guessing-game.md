# Number Guessing Game Rubric (100 points)

| Criteria | Evidence | Points |
|---|---|---|
| Classic mode: random secret number, correct hints, attempt counter, win message | Repository code | 15 |
| Input validation: letters, blank, and out-of-range input are rejected without using an attempt | Repository code | 10 |
| Difficulty levels: correct ranges and attempt limits, remaining attempts shown, loss reveals the number | Repository code | 15 |
| Time challenge: remaining time shown, timeout ends the game and reveals the number, attempt limit still applies | Repository code | 15 |
| Code readability: named settings at the top, clear names, consistent indentation, section comments, correct final values | Repository code | 10 |
| Test plan: at least 10 rows covering every required item, actual results filled in, failures and fixes described | README | 15 |
| Git workflow: three branches merged by pull request, at least 6 descriptive commits, no feature work committed to main | Pull requests and commit history | 15 |
| Environment and README: .venv used and ignored by Git, README explains how to run the game | Repository and README | 5 |
| **Total** | | **100** |

## Difficulty levels required

| Level | Range | Attempts allowed |
|---|---|---|
| Easy | 1 to 50 | 10 |
| Medium | 1 to 100 | 8 |
| Hard | 1 to 500 | 10 |

## Other required details

- Time Challenge gives 60 seconds for the whole round, and the attempt limit still applies.
- On main, DEBUG_SECRET must be None and TIME_LIMIT must be 60.
- The game must be one file named guess.py using only variables, if statements, and loops.
- The README must include a Test Plan table with the columns: #, What I tested, What I did, Expected result, Actual result, Pass?, with at least 10 rows.
