# Shared test vectors

Cases that Django (pytest) and the public site (Vitest) both run, so they agree.

`election_open.json` pins the "open" rule (doc 15 §5.3, A26): an election is open until the end of polling day in its state's time zone. Each case is:

- `polling_day`: the polling date, `YYYY-MM-DD` (as `elections.json` publishes it);
- `jurisdiction`: the election's jurisdiction (`nsw`, `vic`, ..., `aus` for federal);
- `state`: the booth's or unofficial stall's state, or `null`. Only federal elections use it; an unknown or missing state means Perth;
- `now`: the time to check, in UTC;
- `open`: whether submissions and edits are accepted at `now`.
