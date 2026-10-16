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

_To be filled in later._
