# First work, delivery preview and preparation

Local working tree on `c701f80`, temporary workspaces only. The first run of the eight new scenarios failed on missing `first_work` and `preparation`. Additional tests caught missing resume references and an interactive preview that hid the outcome below setup details.

- T001. English and Russian goals reach a reviewed first outcome and a concrete check in one message. Preview and acceptance use the same startup digest. Returning through the CLI keeps registration and documents, shows the current coordinator decision and never dispatches a task.
- T003. The plain blog and portfolio example has three ordered deliverables with acceptance criteria in one `request.md`. Unknown file ownership keeps plain requests sequential. Existing request and backlog files take precedence. A selected Spec Kit feature yielded T002 and T003 together, T004 separately because it shares a path with T002, then T005. No duplicate checklist. The tests cover missing selection and dependencies, a changed plan before approval, and task changes during preparation.
- T006. Runtime inventory and preflight use controlled test inputs. The CLI counts planned downloads, distinguishes a journal from a tested runner and reuses local tools. The tests cover unavailable Docker, native checks and mixed stacks. No project script ran, no host tools were installed and no real downloads or live chat calls occurred.

Verification used the existing virtual environment with offline mode and pytest plugin autoload disabled.

```sh
python -m pytest -q -p no:cacheprovider --tb=short tests/integration/test_{start,start_stack,start_idea,start_interactive,local_client,start_workforce}.py -k "not installed"
files=(src/alveo/bootstrap/start{,_environment,_work,_idea}.py src/alveo/cli/start_interactive.py)
ruff format --check "${files[@]}" tests/integration/test_start_workforce.py
ruff check "${files[@]}" tests/integration/test_start_workforce.py
mypy "${files[@]}"
```

Independent review identified that mentions in blog topics and explicit exclusions could create unwanted features. Seven regression cases initially failed. English and Russian goals and constraints now suppress those suggestions.

77 passed, including 18 new cases. Two wheel-installation checks were excluded in this focused run. Formatting, lint and strict typing passed. This evidence covers local CLI behavior. Installed-client and live host qualification remain separate.
