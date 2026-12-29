# Durable objects for DBOS Transact Java (prototype)

DBOS's December 2026 update introduced durable objects in Python, TypeScript and Go, with "Java and Rust support coming soon". I read the post and the Python tutorial and wanted to see how far the idea goes on top of the Java library that is already released, without forking it. This folder is that prototype: durable objects for `dev.dbos:transact:1.4.0`, the latest release on Maven Central.

Not affiliated with DBOS. Built from the public docs, the December update post and the published 1.4.0 jar. Built by Chaman Kumar with AI-assisted tooling.

## What it looks like

```java
public interface Scout {
  void follow(String topic);
  String currentTopic();
}

public class ScoutImpl extends DurableObject implements Scout {
  @Workflow public void follow(String topic) { state().set("topic", topic); }
  @Workflow public String currentTopic() { return state().get("topic", String.class, "Postgres"); }
}

var objects = new DurableObjects(dbos, jdbcUrl, user, password, appName);
objects.register("Scout", Scout.class, ScoutImpl.class);   // before dbos.launch()
dbos.launch();

objects.ref(Scout.class, "daily-reads").follow("Postgres performance");
// A later request can use the same ID, even after a restart.
String topic = objects.ref(Scout.class, "daily-reads").currentTopic();
```

That mirrors the Python example in the post (`Scout.ref("daily-reads").follow(...)`). What the prototype covers, following the Python durable objects tutorial:

| Python feature | Here |
| --- | --- |
| `@DBOS.durable_object("Scout")`, methods are workflows | `objects.register("Scout", Scout.class, ScoutImpl.class)`, methods carry DBOS's own `@Workflow` |
| `Scout.ref(id)` | `objects.ref(Scout.class, id)`, a typed proxy of the interface |
| `get`, `get_many`, `set`, `set_many`, `clear`, `clear_all`, `keys` | same names on `state()`; `setMany` is one transaction, `getMany` one statement, `keys` sorted |
| state calls inside a workflow are checkpointed as steps | yes: `state.get:<key>`, `state.set:<key>` steps |
| state readable outside any workflow | `objects.state(Scout.class, id)` |
| state scoped to the application | rows keyed by application name |
| start in the background, workflow IDs | `dbos.startWorkflow(() -> ref.method(..), new StartWorkflowOptions(id))`, typed result with `objects.resultOf(handle, Long.class)` |
| recovery lands on the right instance | object name and ID are the workflow's inputs |
| (extra) every call on one instance | `objects.history(Scout.class, id)`, from workflow attributes |

## How it works

DBOS Java registers workflows on a proxy of an interface (`dbos.registerProxy`). The library registers exactly one workflow, `durableObjectInvoke(objectName, objectId, method, argsJson)`. A reference is a `java.lang.reflect.Proxy` of your interface; calling a method on it calls that one workflow. So DBOS checkpoints the object's name, ID, method signature and JSON arguments as the workflow's inputs, and a recovered workflow rebuilds the same instance and calls the same method. Each call also tags its workflow with `objectName`, `objectId` and `method` attributes (through `updateWorkflowAttributes`, which DBOS records as a step), which is what `history()` queries.

State is a table in the DBOS system database, schema `dbos_objects`, one row per (application, object name, object ID, key), values as `jsonb`. Inside a workflow each state call runs through `dbos.runStep`, so its result is checkpointed: after a crash, the recovered workflow reads the values it read before the crash and doesn't write them again. Inside a step, the call is just part of that step.

## Check it yourself

You need Java 17+, Maven and a Postgres you can reach. With Docker:

```sh
docker run -d --name dbos-pg -p 5432:5432 -e POSTGRES_PASSWORD=dbos postgres:16
export DBOS_SYSTEM_JDBC_URL=jdbc:postgresql://localhost:5432/dbos_objects_demo PGUSER=postgres PGPASSWORD=dbos
```

DBOS creates the database on first launch. (I ran everything below against a local Postgres 16 started with `pg_ctl`; the Docker line is the usual equivalent.)

**1. One object, two JVMs.** Each `mvn exec:java` is a new process; the second one reads what the first wrote.

```
$ mvn -q compile exec:java -Dexec.args="follow 'Postgres performance'"
daily-reads now follows: Postgres performance
$ mvn -q exec:java -Dexec.args="topic"
daily-reads follows: Postgres performance
$ mvn -q exec:java -Dexec.args="history"
02cf6933-e747-4344-b6be-4e4c49e1403c  currentTopic()  SUCCESS
0733e544-1036-43ce-ae84-8642b53daf11  follow(java.lang.String)  SUCCESS
```

(Workflow IDs differ on each run.)

**2. A crash in the middle of a method.** `Account.depositInTwoParts(1000)` adds 500, writes a ledger row (an outside side effect), then adds the other 500 and writes a second row. With `DO_CRASH_AT=after-part-1` the JVM is killed with `Runtime.halt` right after the first row. The second command is a fresh JVM: `dbos.launch()` finds the pending workflow and finishes it on the same account.

```
$ DO_CRASH_AT=after-part-1 mvn -q exec:java -Dexec.mainClass=dev.bytekumar.dbosobjects.example.AccountCrashDemo -Dexec.args="start"
CRASH at after-part-1 (Runtime.halt, no shutdown hooks)
$ mvn -q exec:java -Dexec.mainClass=dev.bytekumar.dbosobjects.example.AccountCrashDemo -Dexec.args="recover"
recovered result 1000
balance 1000
ledger [part-1=500, part-2=1000]
```

The balance is 1000, not 1500, and `part-1` is in the ledger once. The recovered workflow's checkpoints (`psql ... -c "select function_id, function_name from dbos.operation_outputs where workflow_uuid='deposit-acct-1-0001' order by 1"`):

```
 function_id |         function_name         
-------------+-------------------------------
           0 | DBOS.updateWorkflowAttributes
           1 | state.get:balance
           2 | state.set:balance
           3 | ledger.part-1
           4 | state.get:balance
           5 | state.set:balance
           6 | ledger.part-2
```

**3. Tests.** `mvn test` runs 7 tests against the same Postgres:

```
[INFO] Tests run: 7, Failures: 0, Errors: 0, Skipped: 0
[INFO] BUILD SUCCESS
```

They cover: state surviving a restart of DBOS; the exact step names a method records; instance isolation, `setMany`/`getMany`/`keys`/`clear`/`clearAll` and access outside workflows; `history()`; registration errors; the crash above run in a child JVM; and a control. The control (`NaiveAccountImpl`) is the same method with its balance read and written by plain JDBC instead of `state()`. After the same crash it ends at 1500, and the test expects exactly that, so the crash test is shown to catch a double-applied write.

The outputs above are saved in `evidence/`.

## Limits

- It's a library on top of 1.4.0, not a change to DBOS. All objects share one workflow name, `durableObjectInvoke`, so the DBOS console lists calls under that name; the method and object are in the workflow attributes. Built in, the object name and method would be first-class.
- No locking, same as the Python version: two concurrent calls on one instance can overwrite each other's read-modify-write. The Python docs' answer (a partitioned queue with the object ID as partition key, concurrency 1) should carry over through `StartWorkflowOptions.withQueue(...).withQueuePartitionKey(id)`, but I haven't written a test for it.
- Arguments, return values and state go through Jackson (JSON), so they need to be JSON-friendly types. `getMany` returns plain JSON types (Integer, Map, List), not your classes.
- A call started with `dbos.startWorkflow` returns its value as JSON from the handle; use `objects.resultOf(handle, Type.class)`.
- Tested on one machine with Postgres 16 and Java 21, single executor. Not tested with Conductor or several executors.

## Layout

- `src/main/java/dev/bytekumar/dbosobjects/`: `DurableObjects` (registry, refs, dispatch), `ObjectState` (state API), `StateStore` (JDBC), `DurableObject` (base class), `ObjectInvoker` (the one workflow)
- `src/main/java/.../example/`: `Scout`, `Account`, the crash demo and the control type
- `src/test/`: the tests
- `evidence/`: output of the commands above, from a clean copy against a fresh database
- `WALKTHROUGH.md`: how it works, for me before a call

About me: I'm finishing an MS in CS at Northeastern (December 2026) and was the lead TA for CS4530. This summer I built a predicate layer on PostgreSQL's analyzer and executor as an SDE intern on Amazon Redshift. GitHub: byteKumar.
