"""The chat panel shows assistant text as text: HTML in a reply is escaped, only the bold and table markup of the panel is HTML."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = r"""
const fs = require('fs');
let src = fs.readFileSync('__CHAT_JS__', 'utf8');
// expose renderMarkdown for the check: run the file with a stub browser and capture the function
src = src.replace(/\}\)\(\);?\s*$/, 'globalThis.__render = renderMarkdown;\n})();');
const noop = () => ({ addEventListener(){}, appendChild(){}, classList: {add(){}, remove(){}, contains(){return false}}, style: {}, querySelector(){return null}, querySelectorAll(){return []}, setAttribute(){}, getAttribute(){return null}, insertAdjacentHTML(){}, set innerHTML(v){}, get innerHTML(){return ''} });
globalThis.document = { getElementById: () => null, createElement: noop, addEventListener(){}, body: noop(), querySelector: () => null, querySelectorAll: () => [], readyState: 'complete' };
globalThis.window = globalThis; globalThis.localStorage = { getItem(){return null}, setItem(){}, removeItem(){} };
try { (0, eval)(src); } catch (e) { console.log('load error', e.message); }
const r = globalThis.__render;
if (!r) { console.log('renderMarkdown not exposed'); process.exit(2); }
const out = r('**bold** <img src=x onerror=alert(1)>\n| a | b |\n|---|---|\n| <script>x</script> | 2 |');
console.log(out);
const ok = !/<img|<script/.test(out) && out.includes('<strong>bold</strong>') && out.includes('&lt;img') && out.includes('<table');
console.log(ok ? 'XSS check passed' : 'XSS check FAILED');
process.exit(ok ? 0 : 1);

"""


@unittest.skipUnless(shutil.which("node"), "node is needed to run the page script")
class ChatEscapeTest(unittest.TestCase):
    def test_html_in_an_assistant_reply_is_escaped(self):
        script = CHECK.replace("__CHAT_JS__", str(ROOT / "web" / "crop_chat.js"))
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("XSS check passed", done.stdout)


if __name__ == "__main__":
    unittest.main()
