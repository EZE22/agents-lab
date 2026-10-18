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

## Scoring guide

Each row's points are split across its parts. A part that fully works earns all its points, a part that partly works earns half, and a missing part earns zero. A row's score is the sum of its parts.

| Row | Part | Points |
|---|---|---|
| Classic mode (15) | Random secret number | 3 |
| Classic mode (15) | Too low, too high, and correct hints | 4 |
| Classic mode (15) | Attempts counted | 4 |
| Classic mode (15) | Win message shows the attempt total | 4 |
| Input validation (10) | Letters or symbols rejected | 3 |
| Input validation (10) | Blank entry rejected | 3 |
| Input validation (10) | Out of range rejected | 2 |
| Input validation (10) | Invalid input never uses an attempt | 2 |
| Difficulty levels (15) | Numbered menu that asks again on bad input | 3 |
| Difficulty levels (15) | Correct ranges and attempts for all three levels | 6 |
| Difficulty levels (15) | Attempts remaining shown after each guess | 3 |
| Difficulty levels (15) | Running out of attempts ends the game and reveals the number | 3 |
| Time challenge (15) | Numbered mode menu that asks again on bad input | 2 |
| Time challenge (15) | Seconds remaining shown before each guess | 4 |
| Time challenge (15) | Timeout checked after a valid guess and ends the game | 3 |
| Time challenge (15) | Timeout reveals the number | 4 |
| Time challenge (15) | Attempt limit still applies | 2 |
| Code readability (10) | Named settings at the top | 3 |
| Code readability (10) | Clear variable names | 2 |
| Code readability (10) | Consistent indentation | 2 |
| Code readability (10) | Section comments | 2 |
| Code readability (10) | Correct final values on main | 1 |
| Test plan (15) | Required columns | 2 |
| Test plan (15) | At least 10 rows | 3 |
| Test plan (15) | Covers every required item | 4 |
| Test plan (15) | Actual results filled in and matching what the code does | 4 |
| Test plan (15) | Failures and fixes described where a test failed | 2 |
| Environment and README (5) | .venv listed in .gitignore | 3 |
| Environment and README (5) | README explains how to run the game | 2 |
| Git workflow (15) | Three branches merged by pull request | 5 |
| Git workflow (15) | At least 6 commits with descriptive messages | 5 |
| Git workflow (15) | No feature work committed directly to main | 5 |
