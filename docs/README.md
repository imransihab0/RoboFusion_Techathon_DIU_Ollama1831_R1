# Documentation

| File | What |
|------|------|
| **`RoboFusion_SCS-RG_Ollama1831_R1.pdf`** | The submission PDF (architecture, circuit, API, ER schema, risk formula + justification, and the test-case matrix appendix). |
| `SYSTEM_DOCUMENTATION.md` | Source for the PDF (Section F / Test Cases 26–30). |
| `TEST_CASE_MATRIX.md` | Every TC1–TC31 + bonus mapped to code + how to demo. |
| `VIDEO_RUNBOOK.md` | Shot-by-shot script for the ≤7-minute video (TC31). |
| `build_pdf.mjs` | Regenerates the PDF (Marked + Mermaid + Chrome headless). |

## Rebuild the PDF
```bash
cd docs
curl -s https://cdn.jsdelivr.net/npm/marked/marked.min.js -o marked.min.js
curl -s https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js -o mermaid.min.js
node build_pdf.mjs      # -> RoboFusion_SCS-RG_Ollama1831_R1.pdf
```
Or simply open `SYSTEM_DOCUMENTATION.md` in an editor with a Markdown-PDF/Mermaid
preview and export.
