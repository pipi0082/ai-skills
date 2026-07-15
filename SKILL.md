---
name: cross-system-copy-paste
description: "Cross-system data transfer automation that copies cell text from System A row by row and pastes it into System B row by row, where the two web systems have different cookies/login sessions. This skill should be used when the user needs to migrate or synchronize data between two web-based systems by reading values from a table in system A and writing them into corresponding input fields in system B, iterating through rows sequentially until all rows are processed. Typical triggers include phrases like copying data from system A to system B, cross-system copy paste, data sync between two systems, or transferring table data between web applications."
agent_created: true
---

# Cross-System Copy-Paste Transfer

## Overview

This skill automates the sequential cross-system data transfer workflow:
copy a cell value from System A's table (row by row), paste it into System B's
corresponding input field (row by row), where A and B are two web-based systems
with different login sessions (cookies).

The core script uses **Python + Playwright**, leveraging Playwright's multi
BrowserContext feature to maintain two isolated cookie sessions simultaneously.

## Workflow

The automated workflow follows this exact sequence:

```
A row 1: copy  →  B row 1: paste
A row 2: copy  →  B row 2: paste
A row 3: copy  →  B row 3: paste
...               ...
A row N: copy  →  B row N: paste  (done)
```

Each iteration:
1. On System A page: locate the current row, extract the target cell's text
2. Switch focus to System B page: locate the corresponding row, fill the input field
3. Advance to the next row and repeat until `total_rows` is reached

## When to Use

- Two web-based systems (browsers) with different login accounts/cookies
- Need to copy a specific cell value from A's table and paste into B's input field
- Data needs to be transferred row-by-row in order (not bulk import/export)
- The total number of rows to process is known in advance
- Systems do not have an API for direct data transfer

## Quick Start

### Step 1: Environment Setup

```bash
pip install playwright
python -m playwright install chromium
```

### Step 2: Create Config File

Copy `scripts/config_template.json` to the working directory as `config.json`,
then fill in the actual values:

- `system_a.url`: The URL of System A's data page
- `system_a.cookies`: Cookie string from System A (F12 -> Network -> Cookie header)
- `system_a.row_selector`: CSS selector for table rows in A (e.g., `"table tbody tr"`)
- `system_a.cell_selector`: CSS selector for the cell to copy within each row
- `system_b.url`: The URL of System B's input page
- `system_b.cookies`: Cookie string from System B
- `system_b.row_selector`: CSS selector for rows in B
- `system_b.input_selector`: CSS selector for the input field within each B row
- `total_rows`: Number of rows to process

### Step 3: Run the Transfer

```bash
# Run the script
python scripts/cross_system_transfer.py --config config.json

# Dry run (test reading from A without writing to B)
python scripts/cross_system_transfer.py --config config.json --dry-run

# Resume from a specific row (0-based index)
python scripts/cross_system_transfer.py --config config.json --start-row 10
```

## Key Concepts

### Cookie Isolation

Playwright creates two separate Browser Contexts — one for System A and one for
System B. Each context maintains its own cookie jar, so the two systems' login
sessions never interfere with each other. Cookies can be provided in three formats:

1. **String**: `"name1=value1; name2=value2"` (simplest, from browser DevTools)
2. **Array**: List of cookie objects with `name`, `value`, `domain`, `path`
3. **File path**: Path to a JSON file containing cookie array or cookie string

### Selector Strategy

Both systems use CSS selectors to locate rows and cells/inputs within rows:

- `row_selector`: Selects all row elements (e.g., `"table tbody tr"`)
- `cell_selector` (A): Selects the cell within a row to copy (e.g., `"td:nth-child(2)"`)
- `input_selector` (B): Selects the input field within a row to paste (e.g., `"td:nth-child(3) input"`)

The script queries all rows matching `row_selector`, then uses the row index to
locate the specific row, and searches within that row element for the cell/input.

### Paste Methods

Three paste methods are supported via `system_b.paste_method`:

| Method | Description | Use When |
|--------|-------------|----------|
| `fill` | Sets input value directly (Playwright `fill()`) | Standard inputs, fastest |
| `type` | Simulates keystroke-by-keystroke input | React/Vue inputs needing onChange events |
| `press_ctrl_v` | Simulates Ctrl+V clipboard paste | Rich text editors needing paste events |

## Script Reference

### `scripts/cross_system_transfer.py`

Main automation script. Key features:

- **Dual-context browsing**: Two isolated Browser Contexts for A and B cookies
- **Row-by-row iteration**: Processes rows sequentially with configurable delay
- **Retry mechanism**: Retries failed paste operations (`retry_count` config)
- **Error screenshots**: Saves screenshots of both pages on failure
- **Dry run mode**: Tests data extraction from A without modifying B
- **Resume support**: `--start-row` flag to resume from a specific row
- **Summary report**: JSON summary with success/failure counts and error details

### `scripts/config_template.json`

Configuration template file. Copy and customize for each use case.

### `references/config_guide.md`

Detailed configuration reference covering:
- All config fields with types, defaults, and descriptions
- Cookie acquisition methods (browser DevTools)
- CSS selector finding and validation techniques
- Paste method selection guide
- Troubleshooting common issues
- Security best practices

## Configuration Workflow

When helping a user set up this skill for their specific systems:

1. **Identify the two systems**: Get the URLs for System A (source) and System B (target)
2. **Obtain cookies**: Guide the user to get Cookie strings from both systems via browser DevTools
3. **Determine selectors**: Help the user find the correct CSS selectors for rows, cells, and inputs
   - Use browser console `document.querySelectorAll("selector").length` to verify
4. **Set total_rows**: Determine how many rows need to be processed
5. **Create config.json**: Assemble the configuration file from the gathered information
6. **Dry run first**: Always run with `--dry-run` to verify data extraction works
7. **Run the full transfer**: Execute without `--dry-run` once verified

## Important Notes

- The script assumes all rows are visible on a single page (no pagination)
- If B system requires a submit/save action after paste, set `system_b.submit_selector`
- Cookie expiration: if the script starts redirecting to login pages, refresh cookies
- For large datasets, consider running in batches with `--start-row` for resume capability
- Headless mode (`headless: true`) is faster but `false` is recommended for debugging
