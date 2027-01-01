window.BENCHMARK_DATA = {
  "lastUpdate": 1798836064852,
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
      }
    ]
  }
}