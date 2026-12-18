# Phase 11 — Advanced Visual Editor and Version History

This is an additive patch for the existing Tribal AI Website Builder. It does not replace the existing Groq standalone HTML, Qwen3 selected-file editing, or v0 generation paths.

## Included

- Token-free visual styling controls for standalone `index.html` / HTML files: target selector, accent/background/text colours, font, corner radius and spacing.
- Preview of the unsaved HTML draft before saving.
- In-memory undo/redo and reset for visual-editor changes (bounded to 30 local draft states).
- Owner-scoped backend version history for each saved project file, retaining up to 20 prior snapshots.
- Rollback validates the selected version before replacing the current source; the current source is retained as another version.
- Manual save validates the changed file before writing. Validation failure preserves the existing saved file.
- Atomic file replacement for project source and history JSON.
- No additional AI provider calls for visual styling, undo/redo, preview, or rollback.

## Scope and honest limitations

- The visual editor currently applies safe CSS overrides to a curated selector list. It is not click-to-select DOM editing, a full Figma-like canvas, or a universal React/Next visual editor.
- The visual editor is enabled for standalone HTML files. Framework projects retain the existing source editor, preview route, Qwen3 file edit and download workflow.
- Undo/redo is an unsaved browser-session draft feature. Persistent history is provided by backend snapshots after successful saves.
- The existing preview mechanisms remain unchanged: v0 uses its isolated hosted preview; standalone HTML uses the Streamlit HTML preview; framework projects still require their supported preview/build workflow.
- Static validation is not a browser end-to-end test and cannot prove backend integrations, authentication, payments, or database workflows.
- Existing projects must be saved through the patched backend to begin accumulating snapshots; older source versions cannot be reconstructed retroactively.

## Files to replace

Copy these files into the matching locations in the repository:

1. `backend/project_builder/project_manager.py`
2. `backend/project_builder/generator_router.py`
3. `frontend/views/website_builder.py`

No new Python package is required.

## PowerShell installation

From the repository root, first back up the three files, then copy the patch files into their matching paths. Example (adjust the extracted patch directory):

```powershell
Copy-Item backend\project_builder\project_manager.py backend\project_builder\project_manager.py.phase11-backup
Copy-Item backend\project_builder\generator_router.py backend\project_builder\generator_router.py.phase11-backup
Copy-Item frontend\views\website_builder.py frontend\views\website_builder.py.phase11-backup

Copy-Item .\phase11_advanced_editor_patch\backend\project_builder\project_manager.py backend\project_builder\project_manager.py -Force
Copy-Item .\phase11_advanced_editor_patch\backend\project_builder\generator_router.py backend\project_builder\generator_router.py -Force
Copy-Item .\phase11_advanced_editor_patch\frontend\views\website_builder.py frontend\views\website_builder.py -Force
```

## Targeted verification

```powershell
python -m py_compile backend\project_builder\project_manager.py backend\project_builder\generator_router.py frontend\views\website_builder.py
python -m pytest -q tests\test_phase11_advanced_editor.py
```

The included tests exercise project-file version snapshots, rollback, retention limits, hidden history storage, and integration markers. They do not replace the user's full application regression tests.

After applying, restart the backend and Streamlit frontend. Open an existing project containing `index.html`, try the visual controls, preview the draft, save once, then inspect Version History. Confirm a rollback restores the earlier file. Do not run AI editing just to test the visual controls; those controls are local and token-free.
