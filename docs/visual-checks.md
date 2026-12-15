# Review web behavior and private screenshots

Use `alveo team checks` to turn one expected behavior into a test you
can read and a Playwright scenario you can inspect. For example, clicking
the button on the home page should reveal a heading containing “Lilac”.

```sh
behavior='{"path":"/","actions":[{"click":"button"}],"expect":{"text":"h1","value":"Lilac"}}'
printf '%s\n' "$behavior" | alveo team checks
```

The draft shows Given, When and Then in `test`. The array in
`scenario.pw.json` can also serve as a [read-only browser case](cli-guide.md#example-browser-check)
after owner review. Drafting needs no project, account or Docker. It writes
no files and starts no tests.

The input is one JSON object of at most 24,000 bytes. Use a local
`path`, up to 18 optional `actions`, and one final `expect`. Selectors
must match a single element. Keep secrets and personal data out of
source files, example values and expectations.

| Goal | Example |
| --- | --- |
| Click or scroll | `{"click":"button"}` or `{"scroll":"footer"}` |
| Fill or press a key | `{"fill":"#search","value":"Lilac"}` or `{"press":"#search","value":"Enter"}` |
| Check visibility | `{"visible":"main"}` |
| Find text in a visible element | `{"text":"h1","value":"Lilac"}` |
| Check an exact local URL | `{"url":"/articles/"}` |

## Run the reviewed scenario

Use an owner-only directory outside the project for `STATE`. Prepare
the [pinned browser tools](cli-guide.md#preparation-and-results)
separately with `alveo team web`. The React tool set includes the
browser needed for static sites. The checks command never downloads
tools or installs dependencies.

From a small static site containing `index.html`, preview the exact run.
Repeat `--file` for each local stylesheet, script or other HTML page.

```sh
printf '%s\n' "$behavior" | alveo team checks \
  --file index.html --store "$STATE" --screenshots
```

Review the steps, file hashes, tool identity, store and capture setting.
Set `digest` to the preview's digest only after approval. Repeat the
same input and options.

```sh
printf '%s\n' "$behavior" | alveo team checks \
  --file index.html --store "$STATE" --screenshots --approve-plan "$digest"
```

Omit `--screenshots` in **both** commands for checks without images.
For a framework project, add `--profile react` or `--profile next` and
select the actual build sources instead of HTML. The supported
[framework subset](cli-guide.md#limits) applies. Select at most 64
UTF-8 source files totaling at most 24,000 bytes. The default `web`
profile serves selected static assets directly. It does no transpilation
or Node testing. Each framework build runs in a separate offline Docker
container before Playwright starts.

## Inspect the result

Check `state` and `tests` in the JSON result. A failed build gives zero
browser checks. A completed scenario gives four checks, including
desktop and phone layouts with both motion preferences. The result is
advisory. No checkout changes, chat messages or acceptance follow.

On a passing run with capture enabled, `directory` identifies the private
`visual-<digest>` folder in the store. Review `desktop.png`,
`desktop-reduced.png`, `phone.png` and `phone-reduced.png` locally.
Each shows the final viewport. No automatic visual comparison is made.
Treat screenshots as sensitive. The CLI returns the location only and
keeps image data out of shared logs. Images remain until you move or
delete them. Repeating an identical capture never overwrites an earlier
set. If a run is interrupted, inspect the private store for completed
or staged folders before retrying. Preview again after any input change.
