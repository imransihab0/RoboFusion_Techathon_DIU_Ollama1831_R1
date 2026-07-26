// Builds SYSTEM_DOCUMENTATION.html (Marked + Mermaid, libraries inlined) then
// renders it to PDF with Google Chrome headless. Libraries are inlined so there
// is no network wait while Chrome is printing.
//
// Usage: node docs/build_pdf.mjs
// Requires: docs/marked.min.js, docs/mermaid.min.js (fetch once from jsdelivr),
//           and Google Chrome installed.
import { readFileSync, writeFileSync } from 'node:fs'
import { execSync } from 'node:child_process'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const R = (f) => readFileSync(join(here, f), 'utf8')

const md = R('SYSTEM_DOCUMENTATION.md') +
  '\n\n<div class="page-break"></div>\n\n# Appendix A — Test-Case Coverage Matrix\n\n' +
  R('TEST_CASE_MATRIX.md')

const marked = R('marked.min.js')
const mermaid = R('mermaid.min.js')

const html = `<!doctype html><html><head><meta charset="utf-8">
<title>SCS-RG System Documentation</title>
<script>${marked}</script>
<script>${mermaid}</script>
<style>
  body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:900px;margin:0 auto;padding:32px;color:#1a1a1a;line-height:1.5}
  h1{border-bottom:3px solid #d2691e;padding-bottom:6px;margin-top:1.4em}
  h2{border-bottom:1px solid #ddd;padding-bottom:4px;margin-top:1.3em}
  code{background:#f4f4f4;padding:1px 4px;border-radius:3px;font-size:90%}
  pre{background:#f7f7f7;border:1px solid #e3e3e3;border-radius:6px;padding:10px;overflow:auto}
  pre code{background:none}
  table{border-collapse:collapse;width:100%;margin:10px 0;font-size:12.5px}
  th,td{border:1px solid #ccc;padding:6px 8px;text-align:left;vertical-align:top}
  th{background:#faf1e6}
  .mermaid{background:#fff;text-align:center;margin:14px 0}
  .page-break{page-break-before:always}
  @page{margin:14mm}
</style></head>
<body><div id="content"></div>
<script id="src" type="text/markdown">${md.replace(/<\/script>/g, '<\\/script>')}</script>
<script>
  marked.setOptions({gfm:true});
  const container = document.getElementById('content');
  container.innerHTML = marked.parse(document.getElementById('src').textContent);
  container.querySelectorAll('pre code.language-mermaid').forEach(el=>{
    const d=document.createElement('div'); d.className='mermaid'; d.textContent=el.textContent;
    el.closest('pre').replaceWith(d);
  });
  mermaid.initialize({startOnLoad:false, theme:'neutral', securityLevel:'loose'});
  mermaid.run();
</script>
</body></html>`

const htmlPath = join(here, 'SYSTEM_DOCUMENTATION.html')
writeFileSync(htmlPath, html)
console.log('wrote', htmlPath)

const pdfPath = join(here, 'RoboFusion_SCS-RG_Ollama1831_R1.pdf')
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
execSync(`"${chrome}" --headless=new --disable-gpu --no-pdf-header-footer ` +
  `--virtual-time-budget=30000 --run-all-compositor-stages-before-draw ` +
  `--print-to-pdf="${pdfPath}" "file://${htmlPath}"`, { stdio: 'inherit' })
console.log('wrote', pdfPath)
