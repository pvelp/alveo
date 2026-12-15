# Test a project with its own tools

In the development build, start in the project directory with `alveo start`.
Return with `alveo team resume`. Both can suggest checks from manifests
and lockfiles. The suggestions never execute scripts or install dependencies.

| What ALVEO sees | What to expect |
| --- | --- |
| Python, Node or a static site | A test suggestion or a compatible built-in profile when there is enough evidence |
| React, Next.js or Astro | A web team suggestion. Astro collection checks need their own explicit setup |
| Go, Rust, Java, .NET, PHP, Ruby, Deno, Elixir, Swift or Dart | A native test command to consider |
| Multiple components or competing package managers | Review the component before choosing tools |
| Missing, unreadable or unfamiliar markers | Continue with planning. Choose a check separately |

Explicit staffing and goals take precedence. ALVEO does not read arbitrary
script bodies into the suggested command. A framework name cannot guarantee
compatibility with the built-in offline tools. The detector considers up to
64 marker files within the discovery limits, up to 2 MiB each and 8 MiB total.

## Use a private test adapter

Use this route if the built-in checks do not match your project. You need
a running local Docker engine, an existing trusted image with the toolchain
and dependencies installed, and a test command that emits JUnit XML on
standard output. The language can be unfamiliar to ALVEO. No plugin code
is loaded on the host.

For example, consider a JavaScript module `sum.js` and an existing Node test
`sum.test.js`. An owner with the pinned Node image already present can put
the following in `project-check.json` in the private journal printed at startup.
Use mode 0600 for the file and 0700 for the directory. Keep both outside
the repository. Never include credentials.

```json
{
  "image": "docker.io/library/node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8",
  "argv": ["/usr/local/bin/node", "--test", "--test-reporter=junit", "sum.test.js"],
  "extensions": [".js"],
  "tests": ["sum.test.js"]
}
```

Ask in the coordinating chat after connecting an author and a separate reviewer.

> Fix addition in sum.js. Use my private project check in Balanced. Keep
> sum.test.js read-only and show the command, inputs and recipients first.

The coordinator uses one explicit code scope for the selected Markdown
request or ready Spec Kit task.

```json
{"profile":"project","editable":["sum.js"],"context":["sum.test.js"]}
```

Review the exact image, argument list and source scope. Confirm that the
command runs the intended tests. ALVEO checks that all declared tests are
read-only inputs. Only the owner can judge whether a particular tool's
options select those tests. The configuration stays private. The employee
sees the selected sources and tests. The first approval covers one assignment,
a test run, up to one repair when allowed, separate review and a fresh run on
the integrated patch. Applying the patch is a separate decision.

## Adapt another stack

Replace the image and arguments with your own trusted offline test runner.
Allow only the required extensions. Use `<none>` for extensionless files.
For a Go project you might include `go.mod` and `sum_test.go` as context,
edit `sum.go`, and select a preinstalled runner that converts test results
to JUnit. Plain `go test` output does not meet the report contract.

- Use a Linux image pinned with `@sha256:`, without declared volumes.
  It must include `/bin/sh`, `/bin/tar` and `/usr/bin/sha256sum`.
  The image receives selected files on stdin and has no network or host mounts.
  ALVEO never pulls it. The job runs as an unprivileged user under resource
  limits in a temporary directory with execution disabled.
- Use an absolute executable and literal arguments. Put conversion logic
  in the trusted image. Shell expressions, package installation and
  credentials do not belong in the adapter.
- Keep snapshots small. The profile handles up to 64 selected text files,
  with the common source and patch size limits. Include all local imports.
  The original checkout stays unchanged during testing.
- Emit a single bounded UTF-8 JUnit document with named test cases.
  Keep diagnostics off stdout and stderr. Empty, malformed and inconsistent
  reports cannot pass. Failures, errors and skipped tests prevent success.
  Results are evidence for review. They cannot establish that an arbitrary
  runner was honest or prove coverage of every requirement.
- If the configuration or selected files change, stop and preview again.
  Missing tools and failed validation do not fall back to a host command.
  Use the dedicated Astro profile for collection objectives.
