# Contributing

Break it, please: a case where two honest indexes would disagree, or somebody loses an item or money, is the most useful thing you can send.

- **Something wrong or unclear:** [open an issue](https://github.com/jonheaven/ump/issues). If it would let somebody take coins or items, write to the
  maintainer privately first.
- **A new chain:** add a row to [chains/chains.json](chains/chains.json) and say where each fact comes from. Add it to `tools/ump-consensus` if you can.
- **A change to a rule:** open an issue first. Then change the text, the code in `reference/` and the test cases together, and add the reason to
  [WHY.md](WHY.md): what was decided, what else was considered, and what it costs.

While UMP is a draft, rules can change. Once it is live, an order that was valid stays valid.

What won't be accepted: anything that needs a central authority, a token, or permission to list.

Before you send it, run the three checks in the [README](README.md#start-here). To write new test cases, use `gen` in place of `check`.
