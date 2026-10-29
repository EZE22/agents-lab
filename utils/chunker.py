# Standard library tools for matching text patterns, defining simple data
# classes, and working with file paths.
import re
from dataclasses import dataclass
from pathlib import Path

# The embedding model library. We will use it in the next step to count tokens.
from sentence_transformers import SentenceTransformer

# The folder that holds the lessons. This file lives in agents-lab/utils, so we
# go up one level to agents-lab and then into the "data" folder.
DATA_FOLDER = Path(__file__).resolve().parent.parent / "data"

# A pattern that recognizes a Markdown heading line, such as "## Sets".
# Group 1 captures the # marks (so we know the level), group 2 captures the title.
HEADING = re.compile(r"^(#{1,3})\s+(.*)$")

# Sections with these titles hold practice questions, not teaching content.
# We tag them so the tutor never answers a learner from an exercise.
EXERCISE_HEADINGS = {"try it yourself", "comprehension check"}

# The embedding model whose tokenizer we will use to count tokens. A tokenizer
# is the part of the model that splits text into the small pieces it reads.
MODEL_NAME = "BAAI/bge-small-en-v1.5"


# A table with at least this many rows is split so that each row becomes its own
# chunk. A single pin for a long table would blur many different topics together.
TABLE_SPLIT_MIN_ROWS = 8


# A Chunk is one piece of a lesson, with everything we need to store and cite it.
@dataclass
class Chunk:
    source: str        # the file the chunk came from
    heading_path: str  # where it sits in the lesson, for example "Sets > Changing a set"
    text: str          # the heading path plus the section text, which is what we will pin
    kind: str          # "lesson" or "exercise"

    # A calculated value: how many words are in the chunk text.
    @property
    def word_count(self) -> int:
        return len(self.text.split())


def chunk_markdown(path: Path) -> list[Chunk]:
    """Read one Markdown file and cut it into chunks at its headings."""
    chunks = []       # the finished chunks we will return
    headings = []     # the current heading trail, as (level, title) pairs
    body_lines = []   # the lines of text collected for the section we are in
    in_code = False   # True while we are inside a fenced code block

    def save_section():
        """Turn the lines collected so far into one chunk and start fresh."""
        body = "\n".join(body_lines).strip()
        body_lines.clear()
        # A heading with nothing under it (like a title followed straight by
        # another heading) has no text to save.
        if not body:
            return
        # Build the trail, for example "Collections > Dictionaries > Missing keys".
        trail = " > ".join(title for _, title in headings)
        # Mark the chunk as an exercise if its section is one of the practice sections.
        is_exercise = headings and headings[-1][1].lower() in EXERCISE_HEADINGS
        kind = "exercise" if is_exercise else "lesson"
        # Put the trail at the top of the chunk text so the pin carries its context.
        chunks.append(Chunk(path.name, trail, f"{trail}\n\n{body}", kind))

    # Go through the file one line at a time.
    for line in path.read_text(encoding="utf-8").splitlines():
        # A line starting with three backticks opens or closes a code block.
        if line.startswith("```"):
            in_code = not in_code

        # Only look for headings outside code blocks, because a "#" inside
        # Python code is a comment, not a heading.
        match = None if in_code else HEADING.match(line)

        if match:
            # We reached a new heading, so finish the section we were building.
            save_section()
            level = len(match.group(1))
            # Drop headings at the same level or deeper, since the new heading
            # replaces them in the trail.
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, match.group(2).strip()))
        else:
            # Ordinary text or code: add it to the section we are building.
            body_lines.append(line)

    # The file ends without a final heading, so save the last section here.
    save_section()
    
    # Split any long table into one chunk per row, and keep every other chunk as is.
    final_chunks = []
    for chunk in chunks:
        final_chunks.extend(split_table_rows(chunk))
    return final_chunks


def split_table_rows(chunk: Chunk) -> list[Chunk]:
    """If a chunk holds a long table, return one chunk per row. Otherwise return it unchanged."""
    # Remove the heading trail from the top of the text, leaving only the section body.
    body = chunk.text[len(chunk.heading_path):].strip()
    lines = body.splitlines()

    # Markdown table lines start with a "|" character.
    table_lines = [line for line in lines if line.startswith("|")]

    # The first two table lines are the header and the separator.
    # The real rows start after those.
    rows = table_lines[2:]

    # A short table stays as a single chunk.
    if len(rows) < TABLE_SPLIT_MIN_ROWS:
        return [chunk]

    header, separator = table_lines[0], table_lines[1]

    # Any text that is not part of the table, such as a sentence introducing it.
    intro = "\n".join(line for line in lines if not line.startswith("|")).strip()

    row_chunks = []
    for row in rows:
        # Use the first cell of the row as its label, for example "Writing {} to make an empty set".
        label = row.strip("|").split("|")[0].strip().replace("`", "")[:60]
        trail = f"{chunk.heading_path} > {label}"

        # Each row chunk repeats the table header so the row still makes sense on its own.
        text = f"{trail}\n\n{intro}\n\n{header}\n{separator}\n{row}"
        row_chunks.append(Chunk(chunk.source, trail, text, chunk.kind))
    return row_chunks


def embed_chunks(model: SentenceTransformer, chunks: list[Chunk]):
    """Turn every chunk into a pin: a list of 384 numbers that represents its meaning."""
    # Collect the text of each chunk. This is what the model reads.
    texts = [chunk.text for chunk in chunks]

    # Encode all the texts at once. Normalizing makes every pin the same length,
    # so comparing pins only measures direction, which is what meaning is.
    return model.encode(texts, normalize_embeddings=True)


def search_chunks(model: SentenceTransformer, chunks: list[Chunk], pins, question: str, top_n: int = 3):
    """Return the top_n chunks whose pins are closest to the pin of the question."""
    # Turn the question into a pin, using the same model and settings as the chunks.
    question_pin = model.encode(question, normalize_embeddings=True)

    # Compare the question pin with every chunk pin at once. Because all pins are
    # normalized, this multiplication gives a similarity score from about 0 to 1.
    scores = pins @ question_pin

    # Sort the chunk positions from highest score to lowest, and keep the top few.
    best_positions = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:top_n]

    # Return each winner together with its score.
    return [(float(scores[i]), chunks[i]) for i in best_positions]

    
def ask(question: str) -> None:
    """Chunk and pin every lesson, then print the chunks closest to the question."""
    model = SentenceTransformer(MODEL_NAME)

    # Gather the chunks from every lesson in the data folder.
    chunks = []
    for path in sorted(DATA_FOLDER.glob("*.md")):
        chunks.extend(chunk_markdown(path))

    # Pin every chunk, then search for the ones closest to the question.
    pins = embed_chunks(model, chunks)
    results = search_chunks(model, chunks, pins, question)

    # Show the score and the heading path of each match. A score near 1 is a
    # strong match, and a score near 0 means the chunk is unrelated.
    print(f"Question: {question}\n")
    for score, chunk in results:
        print(f"{score:.2f}  {chunk.kind:<8}  {chunk.heading_path}")


def main() -> None:
    """Chunk every lesson in the data folder and print a summary with token counts."""
    # Load the embedding model. We only use its tokenizer here, to count tokens.
    model = SentenceTransformer(MODEL_NAME)

    # The most tokens the model can read in one chunk. Anything past this is cut off.
    limit = model.max_seq_length
    print(f"Model reads at most {limit} tokens per chunk\n")

    for path in sorted(DATA_FOLDER.glob("*.md")):
        chunks = chunk_markdown(path)
        print(f"{path.name}: {len(chunks)} chunks")

        for number, chunk in enumerate(chunks, start=1):
            # Count the tokens the model sees when it reads this chunk.
            tokens = len(model.tokenizer.encode(chunk.text))

            # Flag any chunk that is over the limit, because its end would be cut off.
            flag = "  TOO LONG" if tokens > limit else ""

            # Show only the last part of the heading, indented by how deep it
            # sits, so the output reads like an outline of the lesson.
            parts = chunk.heading_path.split(" > ")
            title = "    " * (len(parts) - 1) + parts[-1]
            print(f"{number:>2}  {tokens:>3} tokens  {chunk.kind:<8}  {title}{flag}")

# Run main() only when this file is run directly, not when it is imported.
if __name__ == "__main__":
    # Ask for a question in the terminal. If you press Enter without typing
    # anything, show the list of chunks instead.
    question = input("Ask a question (or press Enter to list the chunks): ").strip()
    if question:
        ask(question)
    else:
        main()
