# Stage 1A Prompt: Figma Frame / Spec -> TestRail CSV

> **Usage:** Copy the prompt below into a **new Antigravity chat**, replace `[PROJECT_NAME]` and `[FIGMA_NODE_URL_OR_SPEC_PATH]`, and **close the chat immediately after Stage 1A finishes** so Stage 2 starts with a cold context.

---

```text
Work inside projects/[PROJECT_NAME]/ for this Stage 1A Figma-to-TestRail task.

Input source (read ONLY this targeted screen/frame — do NOT fetch the entire Figma file):
[FIGMA_NODE_URL_OR_SPEC_PATH]

Instructions:
1. If given a Figma URL with `?node-id=...`, fetch ONLY that node via Figma MCP (`get_figma_data`) without downloading images. If given a local path under `projects/[PROJECT_NAME]/specs/*.md`, read only that trimmed spec file.
   (Optional zero-token pre-step for raw Figma JSON exports: run `..\tools\.venv\Scripts\python.exe core\figma_trimmer.py <raw.json> -o projects\[PROJECT_NAME]\specs\<screen>.md` in cmd.exe first.)
2. Save a concise, non-lossy Markdown summary of the screen hierarchy, component variants/states (disabled, error, loading, hover, selected), conditional labels/tooltips, and exact validation/error strings to `projects/[PROJECT_NAME]/specs/<screen>.md`.
3. Derive Positive, Negative, Boundary, role-based, and state-transition UI & UX sanity test cases covering:
   - Required fields and exact inline validation / helper / error messages
   - Boundary lengths/formats and error recovery states
   - Component state transitions (disabled, loading, hover, selected, modals/tooltips)
   - Role/permission visibility states and primary navigation sanity
4. Save the test suite to `projects/[PROJECT_NAME]/reports/test_cases.csv` in TestRail-importable UTF-8 CSV format with exact header columns:
   Title,Sections Hierarchy,Type,Priority,Preconditions,Steps,Expected Result

Constraints:
- Do NOT write Playwright test code or open a browser in this conversation.
- After confirming `test_cases.csv` is saved, remind me to close this chat before running Stage 2.
```
