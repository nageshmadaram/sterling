# Apex research command center

The admin-only POST /api/v1/apex/validation endpoint runs the same frozen
validation workflow as the local CLI. No request payload selects runs,
paths or settings. Provision STERLING_APEX_VALIDATION to a private JSON
file with exactly owner, account, plan, runs. The plan is the exact frozen
validation JSON and runs is the full list of scoped terminal run IDs.
STERLING_APEX_DB supplies the existing journal. The declaration file is
bounded to 256 KiB; existing research frame and path bounds apply.

The dashboard invokes evaluation manually, never during polling. Stop the
paper worker first. A process-local nonblocking lock prevents overlapping
evaluations, even if the HTTP caller disconnects. This is not a distributed
lock or hard CPU timeout. Only aggregate metrics are returned; ledgers and
raw configuration are omitted. Scope is checked before and after evaluation,
and the frontend displays only a result matching the last observed account
scope. Account changes between status polls may not be immediately visible.
Incomplete net remains unavailable. No report status enables live execution.
