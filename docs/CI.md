# CI and local checks

[Documentation](README.md) · [日本語](CI.ja.md) · [AI policy](../AI_POLICY.md)

The **CI** badge reports repository checks. **AI policy** reports checks of policy documents and commit trailers. Both track `main`. Neither workflow runs CPU RTL or boots an OS yet.

## First run

Install Git and Python 3.12. After cloning, the checks run offline using the Python standard library. You can run them without a RISC-V compiler or kirimasim.

```sh
git clone https://github.com/kurochan001/kirimasim-riscv-soc.git
cd kirimasim-riscv-soc
python3 tools/local_ci.py
```

[Local CI](../tools/local_ci.py) checks policy documents, then runs the unit tests. A successful run ends with `OK` and exits with status 0. To check the latest commit's trailers as well as the working tree, use the following command.

```sh
python3 tools/local_ci.py "$(git rev-parse HEAD^)" "$(git rev-parse HEAD)"
```

The two arguments are full base and head commit IDs. The range includes commits reachable from head that are absent from base. Without arguments the checker skips real commit history.

## GitHub Actions

| Workflow | Triggers | Environment and coverage |
| --- | --- | --- |
| [CI](../.github/workflows/ci.yml) | Push to `main`, pull request, manual dispatch | Ubuntu 24.04 and macOS 26 run the local command with Python 3.12. |
| [AI policy](../.github/workflows/ai-policy.yml) | Push to `main`, pull request | Ubuntu 24.04 checks out full history, checks policy documents and reads trailers in the commit range. |

Both workflows have read-only repository access. Markdown-only changes trigger CI. External service availability and badge delivery do not affect results.

## Diagnosing failures

| Symptom | Where to look |
| --- | --- |
| Translation or link error | Check the file, line and target reported by the [documentation tests](../tests/test_repository.py). They cover inline local links and headings. Check external URLs and Mermaid rendering separately. |
| Ibex example mismatch | Compare the [memory map](PLAN.md#ibex) with the [worked examples](ARCHITECTURE.md#ibex). Check RAM size, register overlap and alignment, first instruction word index, timer vector and byte store result. |
| License mismatch | Inspect the full [LICENSE](../LICENSE) diff, including line endings. Restore the original text if the change was accidental. |
| AI policy error | Check the [policy links](../AI_POLICY.md), version, commercial EDA rules, blank line before the trailers and `Assisted-by` syntax. |
| A job never starts | In Actions, check the branch, commit SHA, event filters and runner allocation. Report setup problems separately from test failures. If a job was cancelled because no runner was assigned, rerun it with `gh run rerun <run ID> --failed`. |

To run each part independently, use these commands.

```sh
python3 .github/scripts/check_ai_policy.py
python3 -B -m unittest discover -s tests -v
```

The [policy checker](../.github/scripts/check_ai_policy.py) exits with 0 on success, 10 for findings and 50 when it cannot complete a check. Human-only commits can omit `Assisted-by`. People check for undeclared AI assistance, the origin of evidence and whether a review took place.

## Shared files and future coverage

The policy script and workflow come from [kirimasim-bench](https://github.com/kurochan001/kirimasim-bench/tree/b7fa802500d20eff0cac44a2159b1ba0537c25d2/.github). The license and reading copies match [kirima-lint](https://github.com/kurochan001/kirima-lint/tree/f6cbebcee424ef0e24913c2c3366d2e127efec9c). The [policy tests](../tests/test_policy.py) create a disposable Git repository to verify range selection and detection of malformed trailers in intermediate commits.

The [Ibex unit tests](../tests/test_ibex.py) exercise image generation and verdicts using synthetic inputs. Run the [RTL regression](IBEX.md) separately. Full xv6 and Linux boots will run separately after measuring elapsed time and memory use.
