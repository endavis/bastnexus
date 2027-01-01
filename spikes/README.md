# Prototypes

Throwaway scripts that tested the riskiest ideas before BastNexus was started. They are not part of
the app, and nothing imports them. The findings are in
[docs/architecture.md](../docs/architecture.md).

| Script | Question | Result |
|---|---|---|
| `launch/launch_test.py`, `launch/launch_test_modified.py` | Do store links and direct launches work on Windows? | Yes, see `launch/launch-test-report.md` |
| `launch/relay_test.py` | Can a browser launch a game on its own PC through the server? | Yes, on one PC |
| `login/login_test.py` | Can Python sign in to the stores and list owned games? | Yes, all three |

The raw result files named in the report are not kept here.
