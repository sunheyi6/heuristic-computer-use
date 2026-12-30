# Author a task definition

Use this only when creating a new task or explicitly changing the task owner's acceptance criteria. The definition is trusted Python separate from the policy. Make a dedicated directory outside the HCU workspace, with only the following inputs. Everything in it will be copied and exported. Avoid secrets, personal data, dependency folders and links.

## task.json

```json
{
  "goal": "Read the visible item matching task['sku']. Return its quantity as an integer or null if missing.",
  "actions": ["view", "wait"],
  "params": {"sku": "A13"},
  "train": ["listed", "absent"],
  "holdout": ["reordered", "out-of-stock"],
  "live": "live"
}
```

Define one unambiguous business result. Choose actions from view, wait, click, fill, select, tap. Use only the actions needed. Define all parameter names and defaults up front. The case ID never goes into the policy. Keep a separate unseen case, preferably with different data. Never grade a candidate solely on its own claim of success.

## adapter.py

Provide two functions with this interface. Use the standard library, synchronous Playwright and `from hcu import Unavailable`. Locate any fixtures relative to `Path(__file__).parent`.

- `prepare(page, case, params)` sets up a fresh Playwright Page. For each local case set controlled HTML or replay a sanitized capture. For the live case visit the authorized site. Return the private verification context. It can include trusted expected data, an event log, or a way to inspect resulting state. Do not put hidden answers in the page. A missing live feed, temporary outage or mismatched publication should raise `Unavailable`.
- `evaluate(case, params, answer, context)` returns an empty list on verified success and a list of concise error strings otherwise. Check types, exact results and any side effects such as duplicate submissions. Handle malformed candidate outputs. Do not echo hidden answers into feedback.
- Optional `FIXTURES` is a mapping or collection of extra supported replay names. Both new training cases and new holdouts passed to relearn must be known to this adapter. If the live site can write data, reproduce changes in a controlled local case before training. Keep tests free of external writes.

Use the user's goal to design the cases, including likely negative examples. Check that an incorrect answer fails and that an independent correct observation passes. Freeze the definition with `hcu init NAME --from PATH`. Changes to an initialized definition require a new task directory. Preserve the previous cases, add new ones and submit the previous active policy as a starting point when appropriate. Never relax the verifier to make a failing policy pass.

## Read-only structured inputs

Set `"backend": "data"` and `"actions": ["view"]` for API responses or file observations. Replace the browser preparation function with `prepare_data(case, params)` returning a pair of JSON-compatible values, the sanitized observation and a private verification context. Only the first reaches the worker in `ui.view()["data"]`. Keep credentials and transport logic in the trusted adapter. Do not put secrets in parameters, error text, observation or workspace files. Keep `evaluate` independent of the submitted implementation. The standalone data runner can use the Python standard library without Chromium.
