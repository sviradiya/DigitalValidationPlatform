# Stage 1B Prompt: Live Web URL -> TestRail CSV (No Figma)

> **Usage:** Copy the prompt below into a **new Antigravity chat**, replace `[PROJECT_NAME]`, `[APP_URL]`, and `[SCREEN_NAME]`, and **close the chat immediately after Stage 1B finishes** so Stage 2 starts with a cold context.

---

```text
Work inside projects/[PROJECT_NAME]/ for this Stage 1B URL-to-TestRail task.

Target live URL: [APP_URL]
Target screen name: [SCREEN_NAME]

Instructions:
1. Use Playwright MCP (`browser_navigate`) to open `[APP_URL]`.
2. Inspect interactive elements using balanced, token-lean lookups:
   - Use targeted `browser_find` queries for standard inputs, labels, links, and buttons.
   - Use **scoped `browser_snapshot`** only on complex containers (modals, dynamic tables, nested iframes, or shadow DOM) when needed for accuracy.
   - Do NOT dump full-page raw HTML or inline base64 screenshots.
3. Save a compact element & verified-locator inventory (element name, ARIA role, state/validation notes, verified `get_by_role` / `get_by_label` / `get_by_placeholder` / `get_by_test_id` locator) to `projects/[PROJECT_NAME]/specs/[SCREEN_NAME].md`.
4. Generate Positive, Negative, and Boundary UI & UX sanity test cases (required fields, inline validation messages, boundary inputs, state transitions, and navigation) into `projects/[PROJECT_NAME]/reports/test_cases.csv` in UTF-8 CSV format with exact header columns:
   Title,Sections Hierarchy,Type,Priority,Preconditions,Steps,Expected Result

Constraints:
- Do NOT write Python/Playwright test code in this chat.
- Read any test credentials strictly from environment variables if login inspection is required (never hardcode secrets).
- After confirming `test_cases.csv` is saved, remind me to close this chat before starting Stage 2 (`prompts/02_csv_to_playwright_sanity.md`).
```
