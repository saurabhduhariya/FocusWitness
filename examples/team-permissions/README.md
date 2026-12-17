# Team Access Management

This manually authored static pair was used for the genuine Gemini witness described in the [Phase 16 evidence](../../evidence/phase-16/team-permissions.md). The candidate's close handler targets the Engineering button. The reference restores focus to the element that opened the dialog. The build tree hashes match the saved run. The [case file](case.json) points at the source-controlled paths and preserves the original expectation. The example sits outside the frozen evaluation corpus.

## Check it with the keyboard

1. Open `candidate/index.html` in Chromium and start from the top of the page. Use Tab to reach Finance's **Manage access** button.
2. Press Enter and check that the **Team permissions** dialog displays **Finance**. Press Escape. Focus goes to Engineering's **Manage access**.
3. Repeat on `reference/index.html`. Focus returns to Finance's **Manage access**.

The files use local HTML, CSS and JavaScript. This manual check needs no model key. For independent key-free application replay, the [bundled booking example](../recorded-run/README.md) includes a portable sealed recording and certified test.

## Run your own investigation

Follow the [installation](../../README.md#installation) and [hosted setup](../../README.md#live-investigation). From the checkout root, run:

```bash
"$app" author examples/team-permissions/case.json --provider gemini --max-provider-requests 8
```

Review the authorized inputs and disclosure, then confirm the supplied draft. A new run has its own model responses and evidence. The [review projection](../../evidence/phase-16/team-permissions.json) records the earlier run's observed tool effects, independent replay and detached outcomes.
