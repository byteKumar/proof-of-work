# Walkthrough: durable objects on DBOS Java

## The idea in one paragraph
A DBOS workflow is a process; a durable object is an entity. It has an ID, state in Postgres, and methods that each run as a short workflow. DBOS shipped this in Python, TypeScript and Go in December 2026 and said Java was coming. This prototype adds it on top of the released Java library (1.4.0) without touching DBOS's code.

## How a call flows
1. `objects.ref(Scout.class, "daily-reads")` returns a JDK dynamic proxy of the `Scout` interface. Nothing is stored yet.
2. Calling `follow("x")` on it serializes the arguments to JSON and calls `ObjectInvoker.invoke("Scout", "daily-reads", "follow(java.lang.String)", "[\"x\"]")`.
3. `ObjectInvoker` is the only class registered with `dbos.registerProxy`, and `invoke` is a `@Workflow`. So DBOS records those four strings as the workflow's inputs before running it.
4. Inside the workflow, the library tags it with attributes (`objectName`, `objectId`, `method`), builds a fresh `ScoutImpl`, binds its name, ID and state, decodes the arguments with the method's real parameter types, and calls the method by reflection.
5. `state().set("topic", "x")` runs inside `dbos.runStep(...)`, so the write and its checkpoint are a step named `state.set:topic`.
6. The return value goes back as JSON and the proxy decodes it to the interface's return type.

On recovery DBOS re-runs `invoke` with the same four inputs. Steps that already finished return their saved output instead of running again, which is why the crashed deposit ends at 1000.

## Key design choices
- **One workflow for all objects.** DBOS Java needs workflows registered before launch, on a proxy. Registering one dispatcher keeps the user's classes plain (no DBOS proxy per instance, since instances are unbounded) and makes the object identity part of the workflow inputs, which is what recovery needs.
- **Signature, not just method name,** in the inputs, so overloads don't collide.
- **State calls are steps only when called from workflow code.** Inside a step they're plain SQL (no nested steps), and outside a workflow they're plain SQL too, so an HTTP handler can read an agent's history.
- **JSON with Jackson 2.x** for arguments, results and state, decoded with the declared generic types so `List<String>` comes back as a list of strings. DBOS 1.4 itself uses Jackson 3; both share the jackson-annotations module, so Jackson 2 has to be 2.22 to match (an older 2.18 broke at runtime with a missing annotation class).
- **Table created on first use,** because DBOS creates the database at launch and the registry exists before launch. The first version created it in the constructor and failed on a fresh database; the clean-copy run caught that.
- **A control test** with unchecked state, so "balance is 1000" is shown to mean something.

## Questions an interviewer might ask
1. **Why not one long-running workflow per object?** The DBOS post covers it: history grows forever, recovery replays all of it, and code upgrades get hard. Here each call has its own short history and the state is just rows.
2. **What happens if two calls hit the same object at once?** Nothing stops them, same as Python. A read-modify-write can lose an update. The fix is to route calls for one object through a partitioned queue with concurrency 1 and the object ID as the key, so each object gets a mailbox. I described it but didn't test it.
3. **Why is the state write a step and not a DBOS transaction step?** Simplicity: `runStep` checkpoints the output after the write commits. There's a small window where the write commits and the process dies before the checkpoint; the step re-runs and writes the same value again, which is safe for `set` (idempotent) but would not be for an increment done in SQL. A transactional step that commits the write and the checkpoint together would close that window.
4. **How does recovery find the right instance?** The object name and ID are the workflow's inputs, so DBOS stores them with the workflow. On restart it calls `invoke` again with the same inputs; the registry maps the name back to the class.
5. **What would change if this were built into DBOS?** The object name and method would be stored as first-class workflow fields instead of attributes, the console could show objects, and the state table would come from DBOS's own migrations next to its other tables.
