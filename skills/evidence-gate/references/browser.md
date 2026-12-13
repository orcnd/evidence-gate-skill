# Visual evidence with agent-browser

Use the `agent-browser` CLI (Vercel) for anything a user would see in a browser. `agent-browser skills get core` prints
its own guide if you need more than this.

## Mobile check of a page

```bash
agent-browser set viewport 390 844            # iPhone-sized; set it before open, it is kept across tabs
agent-browser open "file://$PWD/index.html"   # local file, or http://localhost:8000/ if a server runs
agent-browser eval "window.innerWidth"        # confirms the width you are testing (prints 390)
agent-browser snapshot                        # accessibility tree: the text that is actually rendered
agent-browser get text ".price"               # one element's rendered text
agent-browser screenshot shot-390.png         # what it looks like
agent-browser close
```

Capture it as evidence so the output is kept with the row:

```bash
EV add --row 3 --claim "visible text at 390px" --covers index.html -- \
  "agent-browser set viewport 390 844 && agent-browser open file://$PWD/index.html && agent-browser eval 'window.innerWidth' && agent-browser snapshot"
agent-browser screenshot shot-390.png
EV add --row 3 --file shot-390.png --claim "screenshot at 390px" --covers index.html
agent-browser close
```

Notes:

- `snapshot` and `get text` read what is rendered, so text hidden by CSS (`display:none`) does not appear in a
  snapshot. That is why they beat reading the HTML: the HTML may contain both the old and the new price.
- `agent-browser eval "document.body.innerText"` returns only rendered text (it skips `display:none`), which makes
  a one-line check of what a visitor actually sees.
- `get text` on a hidden element still returns its text. To know what is visible, use `snapshot`, or
  `agent-browser eval "getComputedStyle(document.querySelector('.price-mobile')).display"`.
- If `open` prints "Resource temporarily unavailable (os error 35)", the page usually loaded anyway; run
  `agent-browser get url` to confirm before retrying.
- Look at the screenshot yourself (open the PNG with your file reader) before citing it. A screenshot of an error
  page is evidence of the error.
- Another agent may be driving the default browser session. Add `--session <task-name>` to every agent-browser
  command (or put the commands in a small script with `ab() { agent-browser --session price "$@"; }`) so your
  viewport and page are not changed under you.
- A small check script (set viewport, open, read the visible price, exit 1 if it is wrong) captured with
  `EV add --row N -- ./check-price.sh 390` makes a repeatable before/after check: `--expect-exit 1` before the fix.
- For desktop, `set viewport 1280 800`. Test both when the task says "on mobile" and you changed shared CSS.
