# TurnGuard

[![TurnGuard QA](https://github.com/manikanta-29/turnguard/actions/workflows/qa.yml/badge.svg)](https://github.com/manikanta-29/turnguard/actions/workflows/qa.yml)

**Can a scheduling assistant accidentally book a visit after the caller asks for a human?**

A caller requests 09:00. The appointment lookup is still pending when the caller says “Actually, please get reception.” The assistant transfers the call. Then the old lookup returns. TurnGuard tests whether that late response can still trigger a confirmation or write to the appointment database.

[Read the incident report](INCIDENT.md) · [Inspect a paired trace](example.json) · [View CI runs and downloadable reports](https://github.com/manikanta-29/turnguard/actions)

## What the test measures

TurnGuard replays synthetic, multi-turn healthcare scheduling events against two versions of a local assistant. Both use real WebSocket connections, a separate SQLite database per call and the same scenarios. The baseline deliberately keeps obsolete requests alive. The guarded version invalidates them on transfer, correction, timeout or sustained audio activity.

| Component | Evidence |
| --- | --- |
| Voice workflow simulation | [22 cases](scenarios.py) including partial transcripts, interruptions, noise and corrections |
| Backend and data integrity | [Async WebSocket server](agent.py) and SQLite appointment constraints |
| Regression testing | [Paired load runner](evaluate.py) checks each action and database snapshot |
| Release review | [Offline audit](audit.py) rechecks coverage, inputs and observed outcomes |
| Browser automation | [Playwright](browser_checks.py) checks filters, trace details and mobile-width overflow |
| CI | [Workflow](.github/workflows/qa.yml) uploads raw traces, metrics and a standalone dashboard |

## Reproduce in Python 3.12

Run from this directory in a fresh virtual environment.

~~~sh
python -m pip install -r requirements.txt
python -m pytest -q
python evaluate.py --repeats 10 --concurrency 20
python audit.py results.json guarded
python dashboard.py
python -m playwright install chromium
python browser_checks.py
~~~

Open **report.html** locally. Select **Fixed**, search for **late after transfer**, and expand a row to compare the two database histories. The page requires no server or external scripts. CI publishes the same files under the **call-review** artifact.

For a negative control, run `python audit.py results.json baseline`. Expect HOLD and exit 1. The guarded run returns REVIEW only when all expected calls pass. REVIEW still requires a human decision. Missing scenarios and malformed traces raise errors.

## Measured local run

53 pytest checks passed. Ten repetitions of 22 scenarios yielded 220 calls and 650 messages **per version**, with up to 20 concurrent connections. Repetitions measure consistency under load. They add no new linguistic coverage.

| Measure | Fault-injected baseline | Guarded |
| --- | ---: | ---: |
| Failing scenarios per suite | 8 / 22 | 0 / 22 |
| Failed calls | 80 / 220 | 0 / 220 |
| Median round trip | 15.20 ms | 14.43 ms |
| p95 round trip | 19.64 ms | 22.66 ms |
| p99 round trip | 26.15 ms | 46.11 ms |

The guarded run had higher tail latency. A single sequential comparison cannot establish the cause. The next experiment should randomize version order across runs. Each latency measures one client send through receipt and JSON decoding on loopback. Connection setup is excluded. Calls per second includes setup and teardown.

## Scope and limitations

The server accepts scripted JSON transcript and tool events plus 20 ms PCM16 binary test frames. Two consecutive frames at or above the RMS threshold simulate an interruption. The tone is a reproducible signal fixture. It cannot distinguish speech from sustained noise. The assistant emits action labels such as **stop_audio** and **confirmed**. No speech is played and no patient information is used.

This is a rule-based simulator of the orchestration layer around a voice agent. It does not measure a live LLM, speech recognition accuracy, clinical safety, real phone latency or production database contention. [CareCheck](https://github.com/manikanta-29/carecheck) covers separate model and speech recognition experiments. TurnGuard focuses on event ordering, repeated requests and observable side effects.

## Review another implementation

Adapt output to the [example trace](example.json) format and replay the complete suite. Each trace step needs the original input, observed action and ordered visit list. Store all rows under a version key with a **rows** array, then pass the file and key to **audit.py**. The audit ignores reported pass labels. Binary inputs are identified by length only, so retain original PCM fixtures separately when investigating signal changes.
