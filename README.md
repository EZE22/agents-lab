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

Run the grader from the repo root as a module. Don't use `python agents/code_reviewer.py`, because
that can't import the `utils` package.

```bash
python -m agents.code_reviewer [folder] [--rubric RUBRIC] [-o OUTPUT] [--profile NAME]
```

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
