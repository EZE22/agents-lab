# agents-lab

A personal learning project for building AI agents in Python, progressing toward multi-agent systems.

## Setup

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install the dependencies:

   ```bash
   python -m pip install -r requirements.txt
   ```

   `requirements.txt` includes the local `foundry-client` package as an editable
   install, so that folder must exist at the path listed there.

3. Set up your credentials in the `foundry-client` folder. This project has no `.env`
   of its own: credentials are read by the `foundry-client` package (installed by
   `pip install -r requirements.txt` above), which loads the `.env` in its own
   folder. Create and fill in that `.env` there, following the `foundry-client` README.

## Run

All commands run from the repo root, in the terminal.

### Review or grade one project

Run the grader from the repo root as a module. Don't use `python agents/code_reviewer.py`, because
that can't import the `utils` package.

```bash
python -m agents.code_reviewer [folder] [--rubric RUBRIC] [-o OUTPUT] [--profile NAME]
```

Without `--rubric` it writes a general code review of the folder. With `--rubric` it grades the
project against that rubric file. The report is printed and also saved in `reviews/`, as
`<folder name>-review.md` or `<folder name>-grade.md`. Use `-o` to save it somewhere else. If you
leave out the folder, it asks for one and offers the repo root.

### Choose a profile

**Pick a profile from a menu** (no `--profile`, in a terminal):

```bash
python -m agents.code_reviewer path/to/project --rubric rubrics/number-guessing-game.md
```

The menu lists each profile with its API style, deployment and masked key. Press Enter for the
default, type a number to choose, or `q` to cancel (exit code 1). A profile with several keys opens
a second menu to choose the key. Profiles with a problem are greyed out and can't be chosen.

**Skip the menu** with `--profile NAME` (it uses that profile's first key):

```bash
python -m agents.code_reviewer path/to/project --rubric rubrics/number-guessing-game.md --profile default
```

With no `--profile` and no terminal (for example in a script or when piped), it uses the profile
named `default`.

### Grade a whole cohort

Point `--cohort` at a folder that holds one folder per student. It needs `--rubric`, and it cannot be
combined with a project folder or `-o`.

```bash
python -m agents.code_reviewer --cohort path/to/cohort --rubric rubrics/tic-tac-toe.md --profile default
```

Students are graded one at a time, in name order. Hidden folders and plain files are ignored. A
student with no `.git` folder is skipped and listed in the summary. The profile menu shows once at
the start unless you pass `--profile`.

It writes to `reviews/<cohort folder name>/`:

- `<student>-grade.md`, the full grade report for each student.
- `summary.md`, one table row per student with the total and the rows where points were lost, then
  the skipped students.

Everything it prints goes to standard error. The exit code is 1 if any student was skipped, had a
total that could not be read, or had a remark problem. The rubric's CI row is not scored here. The
instructor checks CI on GitHub and adds it after grading.

**Write a short remark for each student** with `--remarks`:

```bash
python -m agents.code_reviewer --cohort path/to/cohort --rubric rubrics/tic-tac-toe.md --remarks --remark-profile NAME
```

Each graded student also gets `<student>-remark.txt`, plain text to paste into a remark box, and
`summary.md` gets a Remark column. The remark is written from the finished report only. It
describes what went well and where points were lost, with no score, no name and no instructions to
the student. It costs one more model call per graded student. `--remark-profile NAME` uses another
profile for the remarks, for example a cheaper one. Without it, the remarks use the grader's
profile. A remark that fails or breaks a rule is listed at the end of the run and in the summary,
and it never changes the report or the grade. Read each remark before you paste it.

### Grade one student with the four agent pipeline

`--pipeline` grades one project with four agents that run in order. Each agent hands its result to
the next, and the run stops at the first step that does not finish ok, so later steps cost nothing.
It needs a project folder and `--rubric`, and it cannot be combined with `--cohort`.

```bash
python -m agents.code_reviewer path/to/student --rubric rubrics/tic-tac-toe.md --pipeline --profile default
```

The four steps:

1. Files reader. Reads the project files. No model call.
2. Git history reader. Reads the branches, merges and commits. No model call.
3. Grader. Scores the rubric rows from the files and the Git facts.
4. Report writer. Writes a short plain text remark for the student from the grader's report.

The step log goes to standard error, one line per step with the model used and how it ended:

```
Step 1: files reader | model: no model | ok
Step 2: git history reader | model: no model | ok
Step 3: grader | model: <deployment> | ok
Step 4: report writer | model: <deployment> | ok
```

Standard output carries only the remark, so it can be copied cleanly. Two files are saved: the
report as `reviews/<folder name>-grade.md` and the remark as `reviews/<folder name>-remark.txt`. With
`-o path/to/report.md` the report goes there and the remark is saved beside it as
`report-remark.txt`. The exit code is 0 when every step is ok and 1 otherwise. A report that was cut
off at the token limit, or a remark that breaks a rule, is still saved so you can see it.

**Use a cheaper profile for the remark** with `--remark-profile NAME`. Without it, the remark uses
the grader's profile.

**Add the CI points** with `--ci-points N`, where N is between 0 and 10. The program cannot check
CI itself, so you check it on GitHub and enter the points. Without the flag, the report totals only
the graded rows and says CI was not scored. With it, the saved report gets a CI row, a total that
includes the CI points, and the remark at the top under "Comments from your instructor":

```bash
python -m agents.code_reviewer path/to/student --rubric rubrics/tic-tac-toe.md --pipeline --ci-points 10
```

### Embedding test and chunker

These two are the first pieces of the tutor that answers learners from lesson files. Both use the
open source embedding model `BAAI/bge-small-en-v1.5`. The first run downloads the model, so it needs
a network connection and takes longer.

**Embedding test.** Turns three short sentences into vectors and prints how similar they are. The
related pair (a forgotten password and a login change) should score clearly higher than the
unrelated pair (a password and a sales report).

```bash
python -m utils.embedding_test
```

**Chunker.** Splits each Markdown lesson in `data/` into chunks by heading, tags the practice
question sections so the tutor never answers from an exercise, and counts the tokens in each chunk.

```bash
python -m utils.chunker
```

It asks for a question. Press Enter to list every chunk with its token count. A chunk over the
model's limit is flagged `TOO LONG`, because the end of it would be cut off. Type a question
instead to see the best matching chunks with a score, where a score near 1 is a strong match.

### Run the tests

The tests need `pytest`, which is in the dev requirements. Install it once, with the virtual
environment active:

```bash
python -m pip install -r requirements-dev.txt
```

Run the whole suite from the repo root:

```bash
python -m pytest -q
```

Run one test file, or one test by name, while you work on a change:

```bash
python -m pytest tests/test_cohort.py -q
python -m pytest tests/test_cohort.py -k remark -q
```

The tests use a fake model API and temporary folders, so they need no credentials, make no model
calls and cost nothing. The repo builds each change test first: write a failing test, then the code
that makes it pass.
