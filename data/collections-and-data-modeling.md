# Collections and Data Modeling

This week you extend your Python into real data work: collections and file handling, SQL and databases, and the basics of containers and releasing software. It starts here, with the data structures that hold everything the rest of the week builds on. In Week 2 you learned lists and tuples. This article adds dictionaries and sets, and shows how to turn real-world requirements into the right structure. You will use these structures in this week's team project and in the Inventory Management System.

## Why Collections Matter

So far, you've worked with individual variables holding single values. Real applications need to hold groups of related data: a list of books in a store's inventory, a set of customers, a record with multiple fields. Python's built-in collection types are how you model that.

| Type | Looks like | Best for |
|---|---|---|
| List | `["Dune", "Hobbit"]` | An ordered group of items, where order and repeats matter |
| Tuple | `(2, 3)` | A small fixed group that belongs together, like a position |
| Dictionary | `{"title": "Dune", "price": 15.5}` | Looking things up by a name, or describing one thing with several fields |
| Set | `{"sci-fi", "classic"}` | A group of unique items, where you mostly ask "is this in there?" |

## Lists: A Quick Recap

You learned lists in Week 2. A list is an ordered, changeable collection, and it's the type you'll use most often for holding multiple similar things, like a list of books in a small bookstore's inventory.

```python
titles = ["The Hobbit", "Dune", "Project Hail Mary"]

titles.append("The Martian")       # add an item to the end
titles.remove("Dune")              # remove a specific item
first_title = titles[0]            # access by position (index), starting at 0
titles[0] = "The Hobbit (Illustrated)"   # update an item by index

for title in titles:
    print(title)
```

Everything from Week 2 still applies: indexes start at 0, slices stop before the end, and assigning one list to another variable does not copy it.

## Dictionaries

A dictionary stores data as key-value pairs, rather than a simple ordered sequence. You look a value up by its key instead of by a position. This is the natural fit for representing something with multiple named fields, like a single book.

```python
book = {
    "title": "Project Hail Mary",
    "author": "Andy Weir",
    "price": 18.99,
    "quantity": 12
}

print(book["title"])            # access a value by its key
book["quantity"] = 10           # update a value
book["genre"] = "Sci-Fi"        # add a new key-value pair
```

Compare this with the list version, `["Project Hail Mary", "Andy Weir", 18.99, 12]`. In the list, you have to remember that position 3 is the quantity. In the dictionary, the key says so.

### Missing keys

Asking for a key that is not there is an error:

```python
print(book["isbn"])
```

```text
KeyError: 'isbn'
```

There are two safe ways to handle it. Use `in` to check first, or use `.get()`, which returns `None` (or a default you choose) instead of failing:

```python
print("isbn" in book)              # False. "in" checks the keys
print(book.get("isbn"))            # None
print(book.get("isbn", "unknown")) # unknown
```

Use `book["title"]` when the key must exist and its absence would be a bug. Use `book.get("title")` when it might legitimately be missing.

### Looking at all the keys and values

```python
print(list(book.keys()))       # ['title', 'author', 'price', 'quantity', 'genre']
print(list(book.values()))     # ['Project Hail Mary', 'Andy Weir', 18.99, 10, 'Sci-Fi']

for key, value in book.items():
    print(key, "=", value)
```

A plain `for key in book:` loops over the keys. `.items()` gives you each key and its value together, which is the loop you'll write most often.

### Removing entries

```python
genre = book.pop("genre")      # removes the key and returns its value
del book["quantity"]           # removes the key
```

### Rules for keys

- Keys are unique. Setting a key that already exists replaces its value.
- Keys must be unchangeable types: strings, numbers, and tuples work. A list cannot be a key. `{["a"]: 1}` fails with `TypeError: unhashable type: 'list'`.
- Dictionaries remember the order in which keys were added.
- Values can be anything, including lists and other dictionaries.

A tuple can be a key, which is handy for positions on a grid:

```python
grid = {(0, 0): "X", (1, 1): "O"}
print(grid[(1, 1)])                # O
print(grid.get((2, 2), " "))       # a space, for an empty cell
```

### A common pattern: counting

Dictionaries are the natural tool for counting how many times something appears:

```python
votes = ["red", "blue", "red", "green", "red"]

counts = {}
for vote in votes:
    counts[vote] = counts.get(vote, 0) + 1

print(counts)      # {'red': 3, 'blue': 1, 'green': 1}
```

`counts.get(vote, 0)` returns the current count, or 0 the first time a color appears, and the loop adds 1.

### Dictionary comprehensions

Like lists, dictionaries have a one-line way to build a new one:

```python
titles = ["The Hobbit", "Dune", "Project Hail Mary"]
lengths = {title: len(title) for title in titles}
print(lengths)      # {'The Hobbit': 10, 'Dune': 4, 'Project Hail Mary': 17}
```

## A List of Dictionaries

Where a list is good for holding many similar items, a dictionary is good for describing one thing with several distinct attributes. In practice, you'll often combine them: a list of dictionaries, where each dictionary represents one book.

```python
books = [
    {"title": "Project Hail Mary", "author": "Andy Weir", "price": 18.99},
    {"title": "Dune", "author": "Frank Herbert", "price": 15.50},
    {"title": "The Hobbit", "author": "J.R.R. Tolkien", "price": 12.00},
]

for book in books:
    print(f"{book['title']} by {book['author']}, ${book['price']:.2f}")
```

```text
Project Hail Mary by Andy Weir, $18.99
Dune by Frank Herbert, $15.50
The Hobbit by J.R.R. Tolkien, $12.00
```

Notice the single quotes inside the f-string. The f-string itself uses double quotes, so the dictionary keys inside it use single quotes.

This pattern, a list of dictionaries, is one of the most common ways to model a small collection of structured records in Python. It is also the shape of the data you get back from files, web services, and database queries, so it's exactly the kind of structure you'll be working with this week.

## Sets

A set is a collection of unique items with no order. Duplicates disappear automatically.

```python
tags = {"sci-fi", "bestseller", "sci-fi"}
print(len(tags))                # 2, the duplicate was dropped
print("sci-fi" in tags)          # True
```

Sets are written with curly braces like dictionaries, but with no colons. One trap: `{}` on its own is an empty dictionary. To make an empty set, write `set()`.

```python
print(type({}))         # <class 'dict'>
print(type(set()))      # <class 'set'>
```

### Changing a set

```python
tags.add("movie")           # add an item (adding a duplicate does nothing)
tags.discard("nothing")     # remove an item, and no error if it is missing
tags.remove("sci-fi")       # remove an item, but KeyError if it is missing
```

Because sets have no order, there is no `tags[0]`. Trying it raises `TypeError: 'set' object is not subscriptable`. To print a set in a predictable order, use `sorted(tags)`.

### Set operations

Sets are great at comparing groups:

```python
a = {"x", "y", "z"}
b = {"y", "z", "w"}

print(sorted(a | b))     # ['w', 'x', 'y', 'z']  union: in either
print(sorted(a & b))     # ['y', 'z']            intersection: in both
print(sorted(a - b))     # ['x']                 difference: in a but not b
print(sorted(a ^ b))     # ['w', 'x']            in one but not both
```

### What sets are good for

- Removing duplicates: `sorted(set([3, 1, 3, 2, 1]))` gives `[1, 2, 3]`. To remove duplicates and keep the original order, use `list(dict.fromkeys(items))`.
- Fast membership checks: `x in some_set` is much faster than `x in some_list` when the collection is large.
- Tracking things you've seen: a set of visited positions, such as `visited = {(0, 0), (0, 1)}`, then `(0, 1) in visited`.
- Comparing groups: which tags two books share, or which customers are in both lists.

If order or repeats matter, use a list. If you need to look things up by name, use a dictionary. If you only care about uniqueness and membership, use a set.

## Nested Structures

Data often isn't flat. A book might have a list of tags, or a dictionary of supplier info:

```python
book = {
    "title": "Project Hail Mary",
    "price": 18.99,
    "tags": ["sci-fi", "bestseller"],
    "supplier": {
        "name": "Ingram Distribution",
        "restock_days": 5
    }
}

print(book["tags"][0])                    # "sci-fi"
print(book["supplier"]["restock_days"])   # 5
```

Read a chain like `book["supplier"]["restock_days"]` from left to right: first the book, then its supplier, then the restock days.

Nesting lets you model more realistic, complex data, but it also makes code harder to read if it goes too many levels deep. If you find yourself writing `book["supplier"]["contact"]["phone"]["main"]`, that's usually a sign the structure needs to be flattened or reorganized, or that it's time to consider a more formal structure like the classes you learned last week.

### Copies of nested structures

The aliasing problem from the lists article applies here too. `.copy()` makes a shallow copy: the outer dictionary is new, but the lists and dictionaries inside it are still shared.

```python
import copy

shallow = book.copy()
shallow["tags"].append("movie")
print(book["tags"])             # ['sci-fi', 'bestseller', 'movie']  the original changed!

deep = copy.deepcopy(book)
deep["tags"].append("extra")
print(book["tags"])             # ['sci-fi', 'bestseller', 'movie']  no "extra", the deep copy is independent
```

Use `copy.deepcopy()` when you need a fully independent copy of nested data.

## Turning Requirements into Data Structures

Back in Week 2, you gathered requirements as part of the SDLC process: what fields a record needs, what actions a user can take. This week, that translates directly into code.

If your requirements said a book needs a title, author, price, and quantity in stock, your data structure is simply a dictionary with those four keys. If your requirements said the system needs to hold multiple books, you now know that's a list of those dictionaries.

This is a useful habit to build generally: when you're handed a set of requirements, try to sketch the data structure that would hold that information before writing any logic. Ask yourself:

- What's a single "thing" in this system? (A book, a customer, an order.)
- What attributes does that thing have? (Those become dictionary keys.)
- Will there be many of these things? (That's your list.)
- Are any attributes themselves collections? (A book might have a list of tags, or a dictionary within a dictionary.)
- Do you need to look things up quickly by a name or ID? (That suggests a dictionary keyed by that ID.)

### Modeling relationships with IDs

Real data has relationships. One author writes many books. If you copy the author's details into every book, you repeat yourself, and fixing a typo means fixing it in many places. The better pattern is to store each author once and refer to them by an ID:

```python
authors = {
    1: {"name": "Andy Weir"},
    2: {"name": "Frank Herbert"},
}

books = [
    {"title": "Project Hail Mary", "author_id": 1},
    {"title": "Dune", "author_id": 2},
    {"title": "The Martian", "author_id": 1},
]

for book in books:
    author = authors[book["author_id"]]
    print(book["title"], "by", author["name"])
```

```text
Project Hail Mary by Andy Weir
Dune by Frank Herbert
The Martian by Andy Weir
```

The `author_id` in each book is a reference to an entry in `authors`. The dictionary lookup does the "join." You can also group books by author:

```python
by_author = {}
for book in books:
    by_author.setdefault(book["author_id"], []).append(book["title"])

print(by_author)      # {1: ['Project Hail Mary', 'The Martian'], 2: ['Dune']}
```

`setdefault` returns the list for that key, creating an empty one first if it doesn't exist yet. Remember this pattern of IDs and references. Databases are built on exactly this idea, and you'll meet it again in the SQL articles later this week, where the IDs are called keys and the lookup is called a join.

## A Worked Example: Comparing Two Lists of Records

A very common job is comparing the same kind of records from two sources: which items are in one list but not the other, which are in both but disagree, and which appear twice. Here are the stock counts for a small hardware store, from the warehouse and from the shop. Each is a list of dictionaries, and each item has a SKU, a code that identifies the product:

```python
warehouse = [
    {"sku": "H-100", "name": "Claw hammer", "quantity": 25},
    {"sku": "W-200", "name": "Adjustable wrench", "quantity": 15},
    {"sku": "S-300", "name": "Screwdriver set", "quantity": 8},
    {"sku": "T-400", "name": "Tape measure", "quantity": 30},
]

shop = [
    {"sku": "H-100", "name": "Claw hammer", "quantity": 25},
    {"sku": "W-200", "name": "Adjustable wrench", "quantity": 12},
    {"sku": "P-500", "name": "Pliers", "quantity": 9},
    {"sku": "T-400", "name": "Tape measure", "quantity": 30},
    {"sku": "T-400", "name": "Tape measure", "quantity": 30},
]
```

Each piece of the job uses the type that fits it.

### Step 1: Look things up by SKU

A list has to be searched from the start every time. A dictionary keyed by SKU finds an item at once:

```python
warehouse_by_sku = {item["sku"]: item for item in warehouse}
shop_by_sku = {item["sku"]: item for item in shop}

print(len(shop), len(shop_by_sku))
```

```text
5 4
```

The shop list has 5 rows, but the dictionary has 4 entries. Keys are unique, so the second T-400 row replaced the first. Building a dictionary hides duplicates without warning, which is why the duplicate check below uses a different tool.

### Step 2: Compare the groups with sets

A dictionary iterates over its keys, so `set(warehouse_by_sku)` is the set of SKUs. The set operations from earlier answer the "who has what" questions:

```python
only_warehouse = sorted(set(warehouse_by_sku) - set(shop_by_sku))
only_shop = sorted(set(shop_by_sku) - set(warehouse_by_sku))
in_both = sorted(set(warehouse_by_sku) & set(shop_by_sku))

print(only_warehouse)
print(only_shop)
print(in_both)
```

```text
['S-300']
['P-500']
['H-100', 'T-400', 'W-200']
```

### Step 3: Compare the records that are in both

For the SKUs in both lists, the dictionaries let you compare the quantities directly:

```python
for sku in in_both:
    warehouse_quantity = warehouse_by_sku[sku]["quantity"]
    shop_quantity = shop_by_sku[sku]["quantity"]
    if warehouse_quantity != shop_quantity:
        print(f"{sku}: warehouse has {warehouse_quantity}, shop has {shop_quantity}")
```

```text
W-200: warehouse has 15, shop has 12
```

### Step 4: Find duplicates

A set remembers what you have seen. Looping over the original list, not the dictionary, shows every row:

```python
seen = set()
duplicates = set()
for item in shop:
    if item["sku"] in seen:
        duplicates.add(item["sku"])
    else:
        seen.add(item["sku"])

print(sorted(duplicates))      # ['T-400']
```

Notice what each type did. The lists hold the records as they arrived. The dictionaries give fast lookup by SKU. The sets answer questions about groups. You will build tools like this in the team project this week, and a database does the same job at a larger scale.

## A dictionary of commands

A dictionary can also hold functions as values. This is how you avoid a long `if` / `elif` chain for every command a user might type in a menu:

```python
def show_stock():
    return "Showing stock."


def quit_program():
    return "Goodbye."


commands = {"list": show_stock, "ls": show_stock, "quit": quit_program}

word = "ls"
if word in commands:
    print(commands[word]())          # Showing stock.
else:
    print("I don't understand.")
```

Notice the parentheses: `commands[word]` finds the function, and `commands[word]()` calls it. Two keys (`"list"` and `"ls"`) can point to the same function. Adding a new command is one new line in the dictionary, with no new `elif`. This pattern, called a command table, is common in real programs.

## Dictionary or Class?

Last week you learned classes. A book could be a dictionary or a `Book` object. Which should you use?

| Use a dictionary when... | Use a class when... |
|---|---|
| The data comes from or goes to a file, web service, or database | You need rules, like "price can't be negative" |
| The fields vary from record to record | You want methods that work on the data, like `sell_copy()` |
| You need something quick and flexible | You want a guaranteed structure that tools can check |
| You're exploring or prototyping | The same shape is used throughout a larger program |

Neither is better. Many programs use both: dictionaries when data comes in from outside, then classes (or dataclasses) for the objects the program works with. A dictionary will not stop you from misspelling a key (`book["pric"]` is a silent bug until it crashes), which is one reason larger programs move to classes.

## Common Operations You'll Use

```python
len(books)                                       # number of items in a list
"Dune" in [b["title"] for b in books]            # check if a value exists
sorted(books, key=lambda b: b["price"])          # sort books by price
[b for b in books if b["price"] < 16.00]         # filter to only books under $16
```

You met the last example in Week 2: a list comprehension, a compact way to build a new list by filtering or transforming an existing one. It's worth getting comfortable reading it, and writing it.

The sort example uses a lambda, a tiny one-line function with no name. `lambda b: b["price"]` means "given a book `b`, return its price." The `key=` argument tells `sorted` what to sort by. It is the same as writing a normal function:

```python
def get_price(book):
    return book["price"]

sorted(books, key=get_price)                  # cheapest first
sorted(books, key=get_price, reverse=True)    # most expensive first
```

A few more tools that pair well with a list of dictionaries:

```python
cheapest = min(books, key=lambda b: b["price"])     # the whole cheapest book
total = sum(b["price"] for b in books)              # add up all the prices
```

## Common Mistakes

The table below lists the mistakes that come up most often with collections.

| Mistake | What happens | Fix |
|---|---|---|
| Reading a missing key with `book["isbn"]` | `KeyError` | Check with `in`, or use `.get()` |
| Misspelling a key when setting it (`book["pric"] = 5`) | A new key is added silently | Use constants for keys, or switch to a class |
| Using a list as a dictionary key | `TypeError: unhashable type` | Use a tuple |
| Writing `{}` to make an empty set | You get a dictionary | Write `set()` |
| Indexing a set (`tags[0]`) | `TypeError` | Sets have no order. Use a list if order matters. |
| Expecting a set to print in a fixed order | Output seems random | Use `sorted(my_set)` |
| `.copy()` on nested data | Inner lists and dictionaries are still shared | Use `copy.deepcopy()` |
| Looping with `for key in book` and expecting values | You get the keys | Use `.items()` for keys and values |
| Changing a dictionary's size while looping over it | `RuntimeError` or skipped items | Loop over a copy (`list(book)`) or build a new dictionary |
| Deep nesting like `a["b"]["c"]["d"]["e"]` | Hard to read and easy to break | Flatten the structure or use a class |
| Copying the same details into many records | Fixes must be repeated everywhere | Store once and refer to it by ID |
| Building a dictionary from records that share a key | Later rows silently replace earlier ones | Check for duplicates with a set first |
| Forgetting parentheses when calling a stored function | The function isn't run | Write `commands[word]()` |

## Try It Yourself

Create a file called `collections_practice.py` and run it with `python3 collections_practice.py`. Try these:

1. Make a dictionary for yourself with name, city, and age. Print each value, change one, and add a new key.
2. Ask for a key that does not exist and read the `KeyError`. Then use `in` and `.get()` to avoid it.
3. Loop through your dictionary with `.items()` and print each key and value.
4. Count how many times each letter appears in a word, using the counting pattern.
5. Build a list of five book dictionaries. Print each one in a sentence, then print the total price.
6. Sort your books by price, then by title. Use a lambda once and a normal function once.
7. Use a list comprehension to get the titles of books under $15.
8. Make a set of tags from a list that has duplicates. Add a tag, discard a tag, and try `remove` on a missing tag to see the error.
9. Given two sets of tags, print the tags both books share and the tags only one has.
10. Remove duplicates from `[4, 2, 4, 1, 2]` two ways: sorted, and in the original order.
11. Build the authors and books structure from this article, then print each book with its author's name. Add a third author and a book to prove that adding data doesn't change your loop.
12. Change a book so it supports multiple authors. What does the data look like, and what does your printing loop need to change?
13. Type in the warehouse and shop lists from the worked example. Print the SKUs that are only in one list and the SKUs in both, then print each quantity mismatch in a sentence.
14. Add a second duplicate to the shop list, a different SKU this time. Does your duplicate check find both? Then change a duplicate row so its quantity is different. Which row does the dictionary keep, and why is that a problem?
15. Build a command table with at least four commands. Add a fifth by changing one line.
16. Make a deep nested book dictionary, copy it with `.copy()`, change an inner list, and show the original changed. Then repeat with `copy.deepcopy`.

## Why This Matters for an FDE

Translating a client's real-world requirements into a clean, sensible data structure is one of the most foundational skills in this role. Get the data model wrong early, and every feature built on top of it becomes harder than it needs to be. Get it right, and the rest of the system tends to follow naturally. Almost all the data you meet on client work, whether from files, web services, or databases, arrives as lists and dictionaries, and recognizing the shape of a structure quickly is what lets you work with it. Customers also rarely have one clean source. They have two exports that disagree, and the first useful thing you can show them is what is missing, what differs, and what appears twice. The idea of storing something once and referring to it by ID is the heart of how databases work, which is where this week goes next.

## Comprehension Check

1. When would you use a list versus a dictionary to model a piece of data?
2. Why is "a list of dictionaries" a common pattern for representing multiple structured records?
3. Given a requirement that a book can have multiple authors, how would you modify the book dictionary example above to support that?
4. What is the difference between `book["isbn"]` and `book.get("isbn")` when the key is missing?
5. Why can a tuple be a dictionary key but a list cannot?
6. What does a set do with duplicates? Name one job where a set is better than a list.
7. Why does `{}` not create an empty set, and what do you write instead?
8. What does `sorted(books, key=lambda b: b["price"])` do? Rewrite the key as a normal function.
9. Why store an author once and refer to it by `author_id`, instead of copying the author's details into every book?
10. What is the difference between `.copy()` and `copy.deepcopy()` for a dictionary that contains a list?
11. In the warehouse and shop example, why does the code use sets of SKUs to find items that are in only one list, but dictionaries to compare quantities?
12. Why did the dictionary built from the shop list have 4 entries when the list had 5 rows, and how did the code find the duplicate?
13. When would you choose a dictionary over a class to hold a book, and when would you choose a class?
