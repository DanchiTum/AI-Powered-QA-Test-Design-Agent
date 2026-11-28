# Confirmed Testing Results

These are the confirmed release results supplied for the project. The website experiments are end-to-end runs of generated Playwright tests; they are distinct from the internal pytest suite.

## Results

| Test run | Passed | Failed | Recorded duration |
| --- | ---: | ---: | ---: |
| Internal pytest suite | 84 | 0 | 6.59 seconds |
| Sreenidhi Practice | 24 | 0 | 26.24 seconds |
| TargetQA | 15 | 0 | 8.03 seconds |
| Codecaf QA Playground | 23 | 0 | 24.31 seconds |
| **Website execution total** | **62** | **0** | **58.58 seconds summed** |

The website total is the sum of the three separately recorded durations, not a separately measured combined run.

During this release audit, the internal suite was rerun: **84 passed in 6.92 seconds**. The table preserves the previously confirmed 6.59-second run; the audit rerun is recorded separately rather than replacing that result.

## Methodology

- The internal pytest suite exercised the application's regression tests.
- For each named practice website, the application generated Playwright tests and the generated tests were executed against that website.
- The recorded counts and durations are the completed test counts and elapsed durations for those runs. All 62 recorded generated tests passed; no failures were reported.
- The application uses AI-assisted structured scenario proposals with semantic validation, rule-based fallback/supplementation, and deterministic Python code generation. The execution totals do not indicate that every scenario originated from AI.

## Interpretation and limitations

- These results demonstrate successful runs for the named sites and recorded conditions only. They do not prove complete coverage of those websites or general reliability on arbitrary targets.
- The supplied run record does not include exact URLs, commit identifiers, operating system, browser/Playwright versions, or a scenario-origin breakdown. Those details are therefore not inferred here, and the measurements may not be exactly reproducible without them.
- The analyzer reads static HTML. JavaScript-generated controls, single-page application states, authenticated areas, and behavior requiring form submission may not be represented in generated tests.
- Unknown server-side outcomes must be explicitly configured or verified manually; generated tests do not establish expected login results, redirects, or application-specific error messages by assumption.
- A successful generated test run is not a security certification or authorization to test other websites.
