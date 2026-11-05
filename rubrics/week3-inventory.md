# Week 3 Inventory Management Rubric (100 points)

| Area | Points | Evidence |
|---|---|---|
| Database and seed data | 10 | schema.sql, seed_db.py, and the row counts in the README |
| Products | 8 | inventory_db.py and the product tests |
| Search | 8 | the search function, the SQL injection test, and a search of the code for SQL built from values |
| Reports | 8 | the report functions and the expected results listed in the README |
| Stock changes and sales | 16 | the with connection: blocks, the failed sale test, and the README section on a failed sale |
| Menu | 4 | main.py and how it handles bad input |
| Tests | 20 | the tests folder, at least 23 tests, and the CI test results |
| Container | 6 | the Dockerfile, .dockerignore, and the README persistence check output |
| Release, backup, and rollback | 8 | tags, CHANGELOG.md, and the README output for the rollback and the backup check |
| Git workflow and CI | 6 | pull requests, commit history, the Actions tab, and PLAN.md |
| README and self-review | 6 | README.md |
| **Total** | **100** | |

## Required details

### Database and seed data
- schema.sql creates five tables: suppliers, products, sales, sale_items, stock_movements.
- Products have a SKU, name, category, supplier, unit price, quantity in stock, and reorder level.
- Sale items record the product, quantity, and price charged at the time of the sale.
- Stock movements record the product, a signed change, a reason (restock, adjustment, or sale), and when it happened.
- The database enforces unique SKUs, required fields, no negative prices or quantities, a valid movement reason, and foreign keys.
- Foreign key checking is on for every connection.
- At least one index supports a join or lookup that is used.
- Running the schema twice does not fail or erase data.
- Tables are STRICT, or the README says SQLite is older than 3.37.
- seed_db.py loads data with placeholders and executemany and prints each table's row count.
- Seed data has 4 suppliers, 12 products in at least 3 categories, 5 sales with 12 sale items, at least 2 never sold products, at least 2 products at or below reorder level, and an empty stock_movements table.

### Products
- Functions exist to add a product, get one product with its supplier name by a join, change a price, and delete a product.
- A product with sales history cannot be deleted.
- Errors are reported for a duplicate SKU, unknown supplier, negative price or quantity, and deleting a sold product.

### Search
- One function matches name, SKU, or supplier name, ignoring case.
- Optional filters combine: category, maximum price, in stock only, low stock only.
- Results are sorted by name.
- Every value goes in through a placeholder. The only SQL text built is fixed SQL and a string of ? marks.
- The text '; DROP TABLE products; -- finds nothing and harms nothing.

### Reports
- Four report functions return rows: stock value by supplier (highest first), low stock with units short, sales by product with units and revenue (highest revenue first), and never sold.
- Money is stored as whole cents and displayed with two decimals.
- The README lists the expected result of each report for the sample data.

### Stock changes and sales
- Restock, adjust, and record a sale are each one transaction inside a with connection: block.
- A helper used inside a transaction never commits by itself.
- Restock refuses an amount of zero or less and logs a restock movement.
- Adjust refuses a change that would make stock negative, changes nothing when refused, and logs an adjustment movement.
- Record a sale takes product and quantity pairs, uses current prices, reduces stock, and logs a sale movement per line.
- A sale with not enough stock, an unknown product, or the same product twice is fully undone.
- Time is a parameter that defaults to the current time.
- The README shows the database before, the failing call with its error message, and the database after.

### Menu
- main.py offers search with filters, product lookup, add product, restock, record a sale, each report, and backup.
- Every database error and text typed where a number is expected gives a friendly message, and the menu never crashes.

### Tests
- At least 23 pytest tests, each on a fresh in-memory database, covering: add product and its refusals (parametrized negatives), change price, delete rules, search by name, SKU, and supplier name (parametrized), each filter, combined filters, dangerous text, restock, restock refusal, adjustment refusal changing nothing, a sale at current prices with stock and movements, a sale failing halfway changing nothing, a sale for an unknown product, each report, and a backup with integrity check and matching row counts using tmp_path.
- Functions take the connection as a parameter. One connect() function turns on foreign keys and row access by column name. Connections close with contextlib.closing. Specific errors such as sqlite3.IntegrityError are caught, not Exception.

### Container
- The database path comes from the INVENTORY_DB environment variable, falling back to a file next to the code.
- A Dockerfile with a pinned Python version and layer ordering that follows the Containerization article, and a .dockerignore.
- The program runs in a container with -it, and data survives in a new container using the same volume.
- The README shows the real output of the image build and the persistence check.

### Release, backup, and rollback
- Git tags v1.0.0 and v1.1.0 and matching Docker image tags.
- Version 1.1.0 adds a banner showing the number of low stock products at menu start, built on feature/low-stock-banner.
- CHANGELOG.md has an entry for each version.
- A backup uses SQLite's backup function, and the README documents a restore.
- The README shows the copy passing PRAGMA integrity_check with the same row counts, and a rollback from 1.1.0 to 1.0.0 with data intact.

### Git workflow and CI
- PLAN.md was written before the code and covers the five tables with constraints and reasons, relationships, each public function's name, inputs, and return value, the steps of restock, adjust, and record a sale with what is undone on failure, and the release plan.
- Six branches: feature/database-and-seed, feature/products-and-search, feature/reports, feature/stock-and-sales, feature/menu-and-container, feature/low-stock-banner.
- Commit messages start with a verb.
- Direct commits to main are only for .gitignore, conftest.py, requirements.txt, and PLAN.md.
- A docker-build CI job builds the image and runs the tests inside it.

### README and self-review
- The README covers what the program does, how to run it, configuration, how to run the tests, Docker deployment, rollback, and backup and restore.
- A self-review of about half a page says what the student would do differently and names one thing they are unsure about for a reviewer to check.

## Scoring guide

Each row's points are split across its parts, 2 points per part. A part that fully works earns all its points. A part that is only partly met or missing earns 0. A row's score is the sum of its parts, and the total is the sum of all rows.

Parts marked "Awarded in full automatically" earn their points with no evidence check, because Adam verifies them by hand. Never mark them Not assessed and never deduct for them.

| Row | Part | Points |
|---|---|---|
| Database and seed data (10) | Five tables with the required columns | 2 |
| Database and seed data (10) | Database enforces unique SKUs, required fields, no negative prices or quantities, and a valid movement reason | 2 |
| Database and seed data (10) | Foreign keys with checking on, an index that is used, schema safe to run twice, and STRICT or a README note | 2 |
| Database and seed data (10) | seed_db.py uses placeholders and executemany and prints each table's row count | 2 |
| Database and seed data (10) | Seed data meets the required counts and the empty stock_movements table | 2 |
| Products (8) | Add a product and get one product with its supplier name by a join | 2 |
| Products (8) | Change a price and delete a product | 2 |
| Products (8) | A product with sales history cannot be deleted | 2 |
| Products (8) | Duplicate SKU, unknown supplier, and negative price or quantity each reported as an error | 2 |
| Search (8) | Matches name, SKU, or supplier name, ignoring case | 2 |
| Search (8) | Category, maximum price, in stock only, and low stock only filters that combine | 2 |
| Search (8) | Results sorted by name | 2 |
| Search (8) | Every value goes in through a placeholder and the injection text does no harm | 2 |
| Reports (8) | Stock value by supplier and low stock reports | 2 |
| Reports (8) | Sales by product and never sold reports | 2 |
| Reports (8) | Money stored as whole cents and shown with two decimals | 2 |
| Reports (8) | README lists the expected result of each report | 2 |
| Stock changes and sales (16) | Restock increases stock and logs a restock movement in one with connection block | 2 |
| Stock changes and sales (16) | Restock of zero or less refused | 2 |
| Stock changes and sales (16) | Adjust changes stock by a signed amount and logs an adjustment movement in one transaction | 2 |
| Stock changes and sales (16) | Adjust that would make stock negative fails and changes nothing | 2 |
| Stock changes and sales (16) | Record a sale creates the sale and lines at current prices, reduces stock, and logs a sale movement per line | 2 |
| Stock changes and sales (16) | Not enough stock, unknown product, or the same product twice undoes the whole sale | 2 |
| Stock changes and sales (16) | Time passed as a parameter with the current time as default, and helpers never commit by themselves | 2 |
| Stock changes and sales (16) | README shows the database before, the failing call with its error, and the database after | 2 |
| Menu (4) | Menu offers search with filters, lookup, add, restock, sale, each report, and backup | 2 |
| Menu (4) | Friendly message for database errors and text typed where a number is expected, and no crash | 2 |
| Tests (20) | At least 23 tests in the tests folder | 2 |
| Tests (20) | Fresh in-memory database for each test and functions take the connection as a parameter | 2 |
| Tests (20) | Product tests for add, parametrized refusals, change price, and delete rules | 2 |
| Tests (20) | Search tests for name, SKU, and supplier name (parametrized), each filter, combined filters, and dangerous text | 2 |
| Tests (20) | Restock, refused restock, and refused adjustment that changes nothing | 2 |
| Tests (20) | Sale tests for current prices, stock and movements, a sale failing halfway, and an unknown product | 2 |
| Tests (20) | Report tests and a backup test with integrity check and row counts using tmp_path | 2 |
| Tests (20) | One connect() function turns on foreign keys and column name access and is used everywhere | 2 |
| Tests (20) | Connections closed with contextlib.closing and specific errors caught, not Exception | 2 |
| Tests (20) | Awarded in full automatically: tests pass in CI | 2 |
| Container (6) | Database path read from INVENTORY_DB with a fallback file next to the code | 2 |
| Container (6) | Awarded in full automatically: Dockerfile with a pinned Python version and layer ordering, and a .dockerignore | 2 |
| Container (6) | README shows the real image build output and the persistence check output | 2 |
| Release, backup, and rollback (8) | Awarded in full automatically: tags v1.0.0 and v1.1.0 and matching Docker image tags | 2 |
| Release, backup, and rollback (8) | Version 1.1.0 low stock banner and a CHANGELOG.md entry for each version | 2 |
| Release, backup, and rollback (8) | Backup uses SQLite's backup function and a restore is documented | 2 |
| Release, backup, and rollback (8) | README shows integrity_check and matching row counts, and a rollback from 1.1.0 to 1.0.0 with data intact | 2 |
| Git workflow and CI (6) | PLAN.md covers the tables, relationships, functions, transaction steps, and release plan | 2 |
| Git workflow and CI (6) | Awarded in full automatically: six pull requests with titles and descriptions, branches deleted, green CI and Actions tab, docker-build job and image builds, ruff passes | 2 |
| Git workflow and CI (6) | Commit messages start with a verb and direct commits to main only for allowed files | 2 |
| README and self-review (6) | README covers what the program does, how to run it, configuration, and how to run the tests | 2 |
| README and self-review (6) | README covers Docker deployment, rollback, and backup and restore | 2 |
| README and self-review (6) | Self-review of about half a page with what to do differently and one thing to check | 2 |
