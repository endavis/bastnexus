window.BENCHMARK_DATA = {
  "lastUpdate": 1798894485160,
  "repoUrl": "https://github.com/endavis/bastnexus",
  "entries": {
    "Benchmark": [
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "distinct": true,
          "id": "7d1a6a03ef40975e451e2564f9f098b47038ee55",
          "message": "feat: add the server, web UI and deployment skeleton\n\n- FastAPI server with settings, health checks and the built web UI\n- React and TypeScript page that shows whether the server is ready\n- Container image, Docker Compose file and Helm chart\n- CI jobs for the web UI, image and chart, and PostgreSQL for the\n  database tests\n\nThere are no game features yet.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA",
          "timestamp": "2027-01-01T20:34:48Z",
          "tree_id": "caab89d0be9b6dde5a949b85d5ac9500ecb9c4a7",
          "url": "https://github.com/endavis/bastnexus/commit/7d1a6a03ef40975e451e2564f9f098b47038ee55"
        },
        "date": 1798836064420,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_default",
            "value": 7744990.530905948,
            "unit": "iter/sec",
            "range": "stddev: 1.3115507244401507e-8",
            "extra": "mean: 129.115716282616 nsec\nrounds: 79410"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_with_name",
            "value": 7406190.012661565,
            "unit": "iter/sec",
            "range": "stddev: 1.6123656100781653e-8",
            "extra": "mean: 135.02219066624104 nsec\nrounds: 78168"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_long_name",
            "value": 4369268.534554577,
            "unit": "iter/sec",
            "range": "stddev: 5.391350673530195e-8",
            "extra": "mean: 228.87126119428234 nsec\nrounds: 51031"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 1986700.5560722556,
            "unit": "iter/sec",
            "range": "stddev: 8.080722852689825e-7",
            "extra": "mean: 503.34711838860056 nsec\nrounds: 199243"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 474532.94751087547,
            "unit": "iter/sec",
            "range": "stddev: 2.1152840053487127e-7",
            "extra": "mean: 2.107335234034686 usec\nrounds: 49245"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9ed2cd0c9029426be9f46cf55998287117396988",
          "message": "chore: move to Python 3.15 and publish to GitHub instead of PyPI (merges PR #5, addresses #4)\n\nchore: move to Python 3.15 and publish to GitHub instead of PyPI (#4)\n\n- Support Python 3.15 only, and refresh uv.lock\n- Use Node.js 26 in the container and CI\n- Publish the container image and Helm chart to GHCR, and attach the\n  Python package to the GitHub release\n- Remove the TestPyPI workflow and the PyPI steps\n- Stop Dependabot from proposing Python versions or Node.js majors for\n  the container\n\nAddresses #4\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T20:54:53Z",
          "tree_id": "d0881a39dea227f00326024a1922f54ace9c763e",
          "url": "https://github.com/endavis/bastnexus/commit/9ed2cd0c9029426be9f46cf55998287117396988"
        },
        "date": 1798836928530,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_default",
            "value": 7156016.050128152,
            "unit": "iter/sec",
            "range": "stddev: 2.2393138253179155e-8",
            "extra": "mean: 139.74255968613872 nsec\nrounds: 73552"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_with_name",
            "value": 7083131.625815441,
            "unit": "iter/sec",
            "range": "stddev: 1.3508422882149935e-8",
            "extra": "mean: 141.180490894079 nsec\nrounds: 72276"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_long_name",
            "value": 5328581.911413498,
            "unit": "iter/sec",
            "range": "stddev: 1.662094265447469e-8",
            "extra": "mean: 187.66719112604062 nsec\nrounds: 54577"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2565627.264371601,
            "unit": "iter/sec",
            "range": "stddev: 1.6316569144965915e-7",
            "extra": "mean: 389.7682309066551 nsec\nrounds: 199641"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 458439.60150047275,
            "unit": "iter/sec",
            "range": "stddev: 2.0671183644678438e-7",
            "extra": "mean: 2.1813124274757243 usec\nrounds: 47017"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "73b8b1c0bebf781f44f4ac4aa3c7e729038aae56",
          "message": "feat: add local accounts and sign-in (merges PR #7, addresses #6)\n\nfeat: add local accounts and sign-in (#6)\n\n- First admin is created with a one-time setup code from the server log\n- Server-side sessions, Argon2id passwords and a limit on attempts\n- Admins add, change and delete users; the last admin can't be removed\n- `bastnexus reset-password` for a forgotten admin password\n- Alembic migrations run at startup, waiting for the database if needed\n\nAddresses #6\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T21:15:53Z",
          "tree_id": "69bce0ff763f49e6c57bb6ec2c6ebd9c66b31ed0",
          "url": "https://github.com/endavis/bastnexus/commit/73b8b1c0bebf781f44f4ac4aa3c7e729038aae56"
        },
        "date": 1798838195952,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_default",
            "value": 7175375.698297501,
            "unit": "iter/sec",
            "range": "stddev: 1.3489986353332456e-8",
            "extra": "mean: 139.36552482363672 nsec\nrounds: 73720"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_with_name",
            "value": 6924175.5524301445,
            "unit": "iter/sec",
            "range": "stddev: 2.537016457450254e-8",
            "extra": "mean: 144.4215260615446 nsec\nrounds: 73883"
          },
          {
            "name": "tests/benchmarks/test_bench_core.py::test_bench_greet_long_name",
            "value": 4928966.302176823,
            "unit": "iter/sec",
            "range": "stddev: 5.392495504917303e-8",
            "extra": "mean: 202.8822959407049 nsec\nrounds: 54396"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2576825.4308176218,
            "unit": "iter/sec",
            "range": "stddev: 1.4797024373856448e-7",
            "extra": "mean: 388.0744066091827 nsec\nrounds: 186916"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 424420.2261221242,
            "unit": "iter/sec",
            "range": "stddev: 0.000002330185342240663",
            "extra": "mean: 2.3561553819828003 usec\nrounds: 47306"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0f0541d51993b25b2f949c7e15c973d073e613f5",
          "message": "chore: remove the template's sample code (merges PR #9, addresses #8)\n\n* chore: remove the template's sample code (#8)\n\n- Remove `bastnexus.core`, the `greet` command and the examples, with\n  their tests and benchmarks\n- Rewrite the CLI guide and API reference for BastNexus\n- Let `doit pr_merge` delete `node_modules` and `dist` with a worktree\n\nAddresses #8\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* chore: note the removal of the sample code (#8)\n\nBREAKING CHANGE: `bastnexus.greet`, `bastnexus.core` and the `bastnexus greet` command are gone. They were the project template's sample code and have no replacement.\n\nAddresses #8\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T21:29:36Z",
          "tree_id": "0832b51fc8c8c8071fd8568eceef7d5b1d16d71c",
          "url": "https://github.com/endavis/bastnexus/commit/0f0541d51993b25b2f949c7e15c973d073e613f5"
        },
        "date": 1798839006270,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2641589.5118755703,
            "unit": "iter/sec",
            "range": "stddev: 6.706690962658415e-8",
            "extra": "mean: 378.5599524469584 nsec\nrounds: 194970"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 454474.07197755453,
            "unit": "iter/sec",
            "range": "stddev: 5.378828540159058e-7",
            "extra": "mean: 2.2003455458937333 usec\nrounds: 47170"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ee5c39892244b1d4c5ef7ba7b81a59ee22306679",
          "message": "chore: remove the breaking-change check (merges PR #11, addresses #10)\n\nchore: remove the breaking-change check (#10)\n\nIt compares Python functions, which matters for a library. BastNexus is\nan application that nobody imports, so the check failed on routine changes.\n\n- Remove the workflow, its tests and the griffe development package\n- Describe what counts as a breaking change for BastNexus\n\nAddresses #10\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T21:34:35Z",
          "tree_id": "89a0dd1cc4c61c7883da8607961f29038235df90",
          "url": "https://github.com/endavis/bastnexus/commit/ee5c39892244b1d4c5ef7ba7b81a59ee22306679"
        },
        "date": 1798839314689,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3196464.9496145197,
            "unit": "iter/sec",
            "range": "stddev: 4.39477915648282e-8",
            "extra": "mean: 312.84560155136245 nsec\nrounds: 192050"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 570623.8141856046,
            "unit": "iter/sec",
            "range": "stddev: 3.1908665769321725e-7",
            "extra": "mean: 1.7524680448663048 usec\nrounds: 62594"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a2eaa0fa812baedc536af246fb92dbeac13cd801",
          "message": "feat: connect Steam and show its games (merges PR #13, addresses #12)\n\n* feat: connect Steam and show its games (#12)\n\n- Admins save one Steam Web API key, encrypted with AES-256-GCM using\n  BASTNEXUS_SECRET_KEY; `bastnexus generate-key` makes that key\n- Users connect Steam by signing in on its website, then sync on demand;\n  a failed or incomplete sync changes nothing\n- The library lists and searches games, and starts your own through Steam\n- Everyone sees which games others own, unless an account is private\n\nAddresses #12\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* docs: say that remembering store links needs HTTPS (#12)\n\nAddresses #12\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T22:02:43Z",
          "tree_id": "309d874a051ee702f7a5ac45f15236ebfb6e2cdf",
          "url": "https://github.com/endavis/bastnexus/commit/a2eaa0fa812baedc536af246fb92dbeac13cd801"
        },
        "date": 1798840995085,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3593859.019866293,
            "unit": "iter/sec",
            "range": "stddev: 4.107029521879205e-8",
            "extra": "mean: 278.25242850989866 nsec\nrounds: 195008"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 613772.4836491748,
            "unit": "iter/sec",
            "range": "stddev: 1.4674853438074972e-7",
            "extra": "mean: 1.6292682168716905 usec\nrounds: 63927"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e56b8ff8d48645b0c4bbf601f5f7781796e299ba",
          "message": "feat: sync stores in the background and on a schedule (merges PR #15, addresses #14)\n\nfeat: sync stores in the background and on a schedule (#14)\n\n- Sync every account 6 hours after its last sync, or 1 hour after a\n  failed one; an interrupted sync runs again after a restart\n- Connecting and the Sync button return at once, and the Stores page\n  shows when a sync is running\n- Record the decision to do without a job queue for now\n\nAddresses #14\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T22:11:55Z",
          "tree_id": "fc2c08483790dad88396a66f26ebbbf6b4cdff0a",
          "url": "https://github.com/endavis/bastnexus/commit/e56b8ff8d48645b0c4bbf601f5f7781796e299ba"
        },
        "date": 1798841547627,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 4747162.824502087,
            "unit": "iter/sec",
            "range": "stddev: 1.8861415288909316e-8",
            "extra": "mean: 210.65213833378178 nsec\nrounds: 48636"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 821832.6372352577,
            "unit": "iter/sec",
            "range": "stddev: 1.207202127505763e-7",
            "extra": "mean: 1.216792756447491 usec\nrounds: 84696"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "94d4ff38ffea45769061182d20b4ac479040623c",
          "message": "feat: connect Epic and show its games (merges PR #17, addresses #16)\n\n* feat: connect Epic and show its games (#16)\n\n- Users sign in at Epic and paste back the text it shows; the renewal\n  token is stored encrypted and replaced at every sync\n- Titles come from Epic's catalog one by one, so they are saved, and an\n  interrupted first sync continues where it stopped\n- Leave out add-ons and assets by Playnite's rules, and include playtime\n- The library names the store of each game\n\nAddresses #16\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* test: check an Epic message without naming a website (#16)\n\nCodeQL took the assertion for an unsafe check of a web address.\n\nAddresses #16\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* fix: leave out Epic games that are only for phones (#16)\n\nThey can't be started on a PC. Also record how the count compares with\nPlaynite's, which skips EA and Ubisoft games by default.\n\nAddresses #16\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T22:36:13Z",
          "tree_id": "6ffed78435f049ab78ddaafdfc839484ad860de7",
          "url": "https://github.com/endavis/bastnexus/commit/94d4ff38ffea45769061182d20b4ac479040623c"
        },
        "date": 1798843004724,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3698723.4787448905,
            "unit": "iter/sec",
            "range": "stddev: 9.968960378774906e-8",
            "extra": "mean: 270.3635472472075 nsec\nrounds: 198413"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 670896.2108792809,
            "unit": "iter/sec",
            "range": "stddev: 2.5721396280565055e-7",
            "extra": "mean: 1.490543520419341 usec\nrounds: 72088"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "cd11765ca04f1ee45b328f576f306496eac16e28",
          "message": "feat: connect GOG and show its games (merges PR #19, addresses #18)\n\n* feat: connect GOG and show its games (#18)\n\n- Users sign in at GOG and paste back the address it ends on; the code\n  for pasted sign-ins and renewals is shared with Epic\n- Check the list against the total that GOG reports\n- Read playtime from GOG's statistics page when it answers, and keep\n  known values when it doesn't\n- Show Open instead of Play, because Galaxy can only show a game's page\n\nAddresses #18\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* fix: read GOG playtime when some games have none (#18)\n\nOne game with achievements but no playtime made every game unknown.\n\nAddresses #18\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T22:56:47Z",
          "tree_id": "19dc4afac9a5f5ea2c4d5fdf7e136ac9ddeb41ed",
          "url": "https://github.com/endavis/bastnexus/commit/cd11765ca04f1ee45b328f576f306496eac16e28"
        },
        "date": 1798844236875,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 5384759.171066169,
            "unit": "iter/sec",
            "range": "stddev: 1.5757197781760205e-8",
            "extra": "mean: 185.70932668136436 nsec\nrounds: 55813"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 905347.1619977461,
            "unit": "iter/sec",
            "range": "stddev: 7.029146061526358e-8",
            "extra": "mean: 1.1045486659431198 usec\nrounds: 92200"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "073c5656264fcbb3c585ab79a5c14eb8a33e1496",
          "message": "feat: show a game from several stores once (merges PR #21, addresses #20)\n\nfeat: show a game from several stores once (#20)\n\n- Join games from different stores when their titles have the same\n  letters and digits; in doubt, they stay apart\n- Match each entry once, so syncs never undo what an admin changed\n- Admins can join and separate games from the library page\n- The library has one row per game, with a button for each store\n\nAddresses #20\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T23:12:11Z",
          "tree_id": "70ce98b23f284b98328f985fd7c32711867b8da7",
          "url": "https://github.com/endavis/bastnexus/commit/073c5656264fcbb3c585ab79a5c14eb8a33e1496"
        },
        "date": 1798845163507,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3571874.014209246,
            "unit": "iter/sec",
            "range": "stddev: 3.523007959308476e-8",
            "extra": "mean: 279.96508164115176 nsec\nrounds: 190913"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 609975.9221978285,
            "unit": "iter/sec",
            "range": "stddev: 3.713677423386361e-7",
            "extra": "mean: 1.6394089727293828 usec\nrounds: 63080"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "650df93fdcaba92b0ed9831eda9ab5a8c9528b7a",
          "message": "feat: look games up in IGDB (merges PR #23, addresses #22)\n\n* feat: look games up in IGDB (#22)\n\n- Admins can add the credentials of a Twitch app, saved encrypted\n- Find games by their store ID, then by an exact title that only one\n  computer game has\n- Join entries from different stores that are the same IGDB game,\n  except those that an admin separated\n- Show release years, genres and summaries in the library\n\nAddresses #22\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n* fix: find Epic games in IGDB by title (#22)\n\n- IGDB's IDs for Epic games are none of the three that Epic's library\n  has, so don't ask for them\n- Search for titles that differ in punctuation, and accept other names\n  that IGDB lists\n- When several games share a title, take the only one the store sells\n\nAddresses #22\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-01T23:38:21Z",
          "tree_id": "1a1c0d2b84c086bf859b3a8af5635dee645bbbac",
          "url": "https://github.com/endavis/bastnexus/commit/650df93fdcaba92b0ed9831eda9ab5a8c9528b7a"
        },
        "date": 1798846746249,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2378697.31028827,
            "unit": "iter/sec",
            "range": "stddev: 2.112042123447024e-7",
            "extra": "mean: 420.3981715852749 nsec\nrounds: 187266"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 458991.1210221858,
            "unit": "iter/sec",
            "range": "stddev: 2.215618190247889e-7",
            "extra": "mean: 2.178691382467209 usec\nrounds: 47531"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "172e9d514ed2c26a40e27c06f2032c6bf35adb6b",
          "message": "feat: show covers in the library (merges PR #25, addresses #24)\n\nfeat: show covers in the library (#24)\n\n- Fetch each cover from IGDB once, and serve it from the database\n- Show the library as a grid of covers, with a game's stores, details\n  and \"Fix match\" in a dialog\n- Give covers random addresses, so that nobody can test whether a\n  private account has a game\n\nAddresses #24\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-02T11:47:10Z",
          "tree_id": "e3416e975ff001bf575135894cddd45dec5e1c17",
          "url": "https://github.com/endavis/bastnexus/commit/172e9d514ed2c26a40e27c06f2032c6bf35adb6b"
        },
        "date": 1798890814650,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 3204405.785190511,
            "unit": "iter/sec",
            "range": "stddev: 6.473110065715478e-8",
            "extra": "mean: 312.07033910049785 nsec\nrounds: 189862"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 569455.6373432045,
            "unit": "iter/sec",
            "range": "stddev: 3.2505926382540597e-7",
            "extra": "mean: 1.7560630441126204 usec\nrounds: 61798"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2acad739a593be9d8da41d5289a1033ccb43cd00",
          "message": "fix: list Steam games with limited profile features (merges PR #27, addresses #26)\n\nfix: list Steam games with limited profile features (#26)\n\nSteam leaves out the games that its store marks \"Profile Features Limited\",\nand doesn't count them either, unless skip_unvetted_apps is false.\n\nAddresses #26\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-02T11:57:16Z",
          "tree_id": "5a1956e9fe3a913101f0bee3e2e577c8eaa59562",
          "url": "https://github.com/endavis/bastnexus/commit/2acad739a593be9d8da41d5289a1033ccb43cd00"
        },
        "date": 1798891071662,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2566561.882040681,
            "unit": "iter/sec",
            "range": "stddev: 5.233155334986212e-8",
            "extra": "mean: 389.62629617365667 nsec\nrounds: 191608"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 460137.28447492287,
            "unit": "iter/sec",
            "range": "stddev: 1.828550682867627e-7",
            "extra": "mean: 2.1732644446344564 usec\nrounds: 47554"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5d2f42cc3ff3155bfabc15e79a26c80eebde76b0",
          "message": "feat: use store artwork when IGDB has no cover (merges PR #29, addresses #28)\n\nfeat: use store artwork when IGDB has no cover (#28)\n\nGames that IGDB doesn't know show the picture of their store: Steam's\nlibrary picture or else its wide one, and the box art from GOG or Epic.\nThis also gives every game a cover when IGDB isn't set up.\n\nAddresses #28\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-02T12:15:52Z",
          "tree_id": "d8db6a1bc4f9e2448aadbc199154891dc482edb4",
          "url": "https://github.com/endavis/bastnexus/commit/5d2f42cc3ff3155bfabc15e79a26c80eebde76b0"
        },
        "date": 1798892182793,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2493893.6825454957,
            "unit": "iter/sec",
            "range": "stddev: 6.329805794889808e-8",
            "extra": "mean: 400.97940301100107 nsec\nrounds: 198808"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 441659.87330981443,
            "unit": "iter/sec",
            "range": "stddev: 4.4411434510454405e-7",
            "extra": "mean: 2.2641857692571556 usec\nrounds: 47039"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "91c4f4bad126be4974dea67fe8cddb1c1706e7cc",
          "message": "docs: explain how to install a release (merges PR #31, addresses #30)\n\ndocs: explain how to install a release (#30)\n\nAdds steps for Docker Compose and Helm, updates and backups, and what was\nlearned about starting Steam games on Linux.\n\nAddresses #30\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-02T12:29:05Z",
          "tree_id": "e461252ea17493ee0f7ad6a7031eecc8a7a9af49",
          "url": "https://github.com/endavis/bastnexus/commit/91c4f4bad126be4974dea67fe8cddb1c1706e7cc"
        },
        "date": 1798892978022,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2572014.3035060363,
            "unit": "iter/sec",
            "range": "stddev: 5.231215245402454e-8",
            "extra": "mean: 388.8003261244901 nsec\nrounds: 191205"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 455618.7928282073,
            "unit": "iter/sec",
            "range": "stddev: 5.226058803933456e-7",
            "extra": "mean: 2.194817280895289 usec\nrounds: 46971"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b0d3923ea94fba7b03f326dea4089c0d4464777d",
          "message": "release: v0.1.0 (merges PR #32)\n\n* chore: update changelog for v0.1.0\n\n* chore: list each change once in the changelog for v0.1.0\n\nAlso drops the note about the template's sample code, which was never\nreleased.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sbKnYxdyEq8PfnboYA\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2027-01-02T12:54:14Z",
          "tree_id": "c3c39901209077dc8e9bf393f71dc58c4bae06f3",
          "url": "https://github.com/endavis/bastnexus/commit/b0d3923ea94fba7b03f326dea4089c0d4464777d"
        },
        "date": 1798894484726,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_get_logger",
            "value": 2595024.092640942,
            "unit": "iter/sec",
            "range": "stddev: 5.5690266158804665e-8",
            "extra": "mean: 385.3528770063577 nsec\nrounds: 192308"
          },
          {
            "name": "tests/benchmarks/test_bench_logging.py::test_bench_setup_logging",
            "value": 451121.6063359081,
            "unit": "iter/sec",
            "range": "stddev: 3.4794940276721316e-7",
            "extra": "mean: 2.216697196399397 usec\nrounds: 47439"
          }
        ]
      }
    ]
  }
}