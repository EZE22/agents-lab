# Tic-Tac-Toe Rubric (90 points)

The CI row of the student rubric (10 points) is checked by the instructor on GitHub and added after grading. Do not score it, and do not deduct for it.

| Criteria | Points |
|---|---|
| Rules: turns alternate, win and draw detected, invalid moves rejected without losing the turn | 20 |
| AI: Easy is random, Hard never loses on 3x3 | 20 |
| Design: abstract base class, polymorphism, encapsulated Board, no print or input outside main.py | 15 |
| Tests: at least 12, all passing, seeded randomness | 15 |
| Git: two feature branches merged by pull request, at least 8 commits, no feature work committed to main | 10 |
| Plan: PLAN.md has the four sections, at least 6 testable requirements, at least 2 decisions, and a "What changed" section | 5 |
| README: how to run the game and the tests | 5 |
| **Total** | **90** |

## Required details

These details come from the assignment the students were given. They explain the words in the rows above and add no new items.

- The board is 3x3 and X always goes first.
- An invalid move is a taken cell, a cell off the board (including negative numbers), or non-numeric input. It shows a message and does not use up the turn.
- Easy picks a random empty cell. Hard uses the minimax algorithm and never loses when it plays second.
- The abstract base class for the AI players is built with Python's abc module and has a choose_move(board, mark) method. EasyAI and HardAI are subclasses, and the game calls choose_move without knowing which level it has.
- The Board keeps its grid in an attribute that starts with an underscore. Other code uses the Board through its methods.
- Only main.py uses print() and input().
- A random.Random object is passed into the AI classes so tests can seed it. Tests must never depend on unseeded randomness.
- The two feature branches are feature/board-and-rules and feature/ai-opponents.
- Two commits straight to main are allowed: the setup files (.gitignore, conftest.py, requirements.txt) and PLAN.md. Everything else goes through a pull request.
- The four sections of PLAN.md are Goal, Requirements, Components, and Decisions, followed by a "What changed" section.
- The Requirements table in PLAN.md has an ID, the requirement, and how it will be verified.
- Each of the decisions in PLAN.md names the options considered, what was chosen, and why.
- The README explains what the game is, how to run it, and how to run the tests.

## Scoring guide

Each row's points are split across its parts. A part that is fully met earns all its points. A part that is only partly met or missing earns 0. A row's score is the sum of its parts.

| Row | Part | Points |
|---|---|---|
| Rules (20) | Turns alternate | 5 |
| Rules (20) | Win detected | 5 |
| Rules (20) | Draw detected | 5 |
| Rules (20) | Invalid moves rejected without using up the turn | 5 |
| AI (20) | Easy picks a random empty cell | 10 |
| AI (20) | Hard never loses on 3x3 | 10 |
| Design (15) | Abstract base class with choose_move | 4 |
| Design (15) | Polymorphism | 4 |
| Design (15) | Encapsulated Board | 4 |
| Design (15) | No print or input outside main.py | 3 |
| Tests (15) | At least 12 tests | 5 |
| Tests (15) | All passing | 5 |
| Tests (15) | Randomness seeded | 5 |
| Git (10) | Two feature branches merged by pull request | 4 |
| Git (10) | At least 8 commits | 3 |
| Git (10) | No feature work committed to main | 3 |
| Plan (5) | Four sections | 2 |
| Plan (5) | At least 6 testable requirements | 1 |
| Plan (5) | At least 2 decisions | 1 |
| Plan (5) | "What changed" section | 1 |
| README (5) | How to run the game | 2 |
| README (5) | How to run the tests | 2 |
| README (5) | Explains what the game is | 1 |
