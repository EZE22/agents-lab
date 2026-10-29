"""
Mini lesson: Syntax vs Semantics in Python

Syntax  = the rules for how code must be written (grammar / shape).
Semantics = what that code means when it runs (behavior / meaning).

A program can be syntactically valid and still be semantically wrong.
"""


# ---------------------------------------------------------------------------
# 1. SYNTAX — "Is this legal Python?"
# ---------------------------------------------------------------------------
# The interpreter checks syntax first. If the grammar is wrong, Python raises
# SyntaxError and never runs the code.
#
# Valid syntax examples (these parse and run):

x = 10          # assignment is allowed
y = x + 5       # operators need two operands in the right places
if y > 10:      # if needs a condition and a colon
    print(y)    # indented block belongs to the if

# Invalid syntax (do not uncomment — these will not even start running):
#
#   if y > 10   # SyntaxError: missing colon
#   print(y     # SyntaxError: unclosed parenthesis
#   10 = x      # SyntaxError: cannot assign to a literal


# ---------------------------------------------------------------------------
# 2. SEMANTICS — "What does this code do / mean?"
# ---------------------------------------------------------------------------
# Once syntax is fine, semantics is about the intended meaning and the actual
# runtime behavior. Same "shape" of code can mean different things.

a = "3"
b = "4"
print(a + b)    # semantics of + on strings: concatenate → "34"

a = 3
b = 4
print(a + b)    # semantics of + on ints: add → 7

# Both lines above are syntactically fine. The meaning of + depends on types.


# ---------------------------------------------------------------------------
# 3. Syntax OK, semantics wrong (a common bug)
# ---------------------------------------------------------------------------
# This function is legal Python (good syntax) but the logic is incorrect
# (bad semantics for what we claim it does).

def is_even(n: int) -> bool:
    """Return True if n is even.

    Bug: uses `or` instead of checking remainder == 0.
    Syntax is fine; the meaning does not match the docstring.
    """
    return n % 2 == 1 or n % 2 == 0   # always True for any int!


# Correct semantics for the same idea:
def is_even_correct(n: int) -> bool:
    """Return True if n is even."""
    return n % 2 == 0


# ---------------------------------------------------------------------------
# 4. Side-by-side summary in code
# ---------------------------------------------------------------------------

def demo() -> None:
    # SYNTAX concern: must this line be written this way for Python to accept it?
    numbers = [1, 2, 3]          # list literal — correct syntax

    # numbers = [1, 2, 3    # list literral - incorrect syntax - missing closing ]

    # SEMANTICS concern: what does this expression mean / produce?
    total = sum(numbers)         # meaning: add the values → 6
    text = "".join(str(n) for n in numbers)  # meaning: glue digits → "123"

    print("sum semantics:", total)   # 6
    print("join semantics:", text)   # "123"

    # Same operator, different meaning by type (semantics again):
    print("list + list:", [1, 2] + [3])   # concatenate lists
    print("int + int:", 1 + 2)            # numeric add

    print("buggy is_even(4):", is_even(4))                 # True (accident)
    print("buggy is_even(3):", is_even(3))                 # True (wrong!)
    print("correct is_even_correct(3):", is_even_correct(3))  # False



if __name__ == "__main__":
    demo()
    print(
        "\nTakeaway:\n"
        "  Syntax  → Did you write legal Python?\n"
        "  Semantics → Does the program mean / do what you intended?"
    )
