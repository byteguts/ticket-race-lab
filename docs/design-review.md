# Take this to a design review

## Define the protected fact

In this lab each event has at most one issued ticket per seat. The ID only identifies a row. A seat alone is reused tomorrow. Both key columns are required. The constraint protects all writers using this same table and database. Splitting inventory across independent stores changes the problem. Decide which store owns a given event and seat.

A venue that keeps cancelled tickets has another rule. If cancelled rows remain for history, decide whether payment holds and confirmed purchases both consume inventory. A possible exercise is to add an explicit status and replace the full constraint with a partial unique index on (event, seat) for rows whose status is held or issued. Match the conflict target to the new predicate and test a cancellation racing a new sale. A timestamp passing on its own does not change a row. Define who expires a hold and how a late payment is reconciled.

## Plan the transition

1. Run the duplicate report. Check for null or inconsistent seat identifiers. A group count alone cannot identify which customer should keep a ticket.
2. Agree on a resolution with support and payments. Preserve records and remediate existing sales. The lab resets its table between runs. Never use that shortcut on a live store.
3. Account for new writes, backfills and admin tools while the rule is being added. Rehearse lock duration, failure and rollback against representative data. Decide how the application will handle collisions before enforcing the constraint.
4. Check the installed rule and the write path together. Track successful creations, business conflicts, ambiguous outcomes and retries separately.

## Protect the result of a purchase

A 409 does not tell a disconnected customer whether their previous request succeeded. The replay mode stores a successful purchase with a second unique pair of buyer and operation. An insert that returns no row triggers a separate SELECT at READ COMMITTED. The same buyer, key, event and seat must all match before a previous ID is returned.

The example trusts a name, keeps the key only in the open page and records successes only. A real design needs an authenticated principal and tenant, durable client recovery, validation of all relevant request fields, an explicit key lifetime and a policy for in-progress and failed operations. Decide what a retry after cancellation means. External payment or email effects need their own reconciliation. A unique ticket does not guarantee a single charge.

To review a change, ask which component can observe every competing writer, which record survives a lost response and which test would fail if either rule disappeared.
