# How we test

AI writes most of this code and its tests. Tests are here so one person can change it safely. We test what would hurt if it broke, not every line.

For how to write a good test, follow [Writing good tests](writing-good-tests.md).

## What to test

- What the public sees, what gets saved, who can see or do what, and what gets emailed.
- Every bug we fix: write a test that fails because of the bug, then fix it.

## Which kind of test

- **Logic on its own** (dates, distances, matching names): a unit test.
- **Django code that uses the database:** an integration test with real Postgres, through the real web address where there is one.
- **Screens:** unit test the logic behind them and check the screen by hand. After NSW, browser tests for a few main journeys only.
- **AWS and Cloudflare:** check that the setup is valid, read the plan, then check by hand on staging.
- Don't test the same thing twice. Use the simplest kind that would catch the problem.

## Our extra rules

1. Work out the right answer from the requirement, not the code. If the requirement isn't clear, ask.
2. Never weaken, skip or delete a test to make it pass. Every pull request lists the existing tests it changed or removed, and why, or says "none".
3. For important rules, really break the code and check that the test fails. Say in the pull request what you broke and which test caught it.

**Coverage** helps find untested code. It isn't a target.

**Data:** made-up only, never real submissions.

**When they run:** on GitHub, for pull requests into `staging`, `production` and the NSW build branch. Run the slow tests by hand after changing the polling place loader or the made-up data.

## Further reading

- *Software Engineering at Google*: [testing overview](https://abseil.io/resources/swe-book/html/ch11.html), [unit tests](https://abseil.io/resources/swe-book/html/ch12.html) and [when to use fakes](https://abseil.io/resources/swe-book/html/ch13.html)
- [The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html): which kind of test to use
- [Mutation testing](https://www.thoughtworks.com/radar/techniques/mutation-testing): breaking code on purpose to check the tests
