package dev.bytekumar.dbosobjects.example;

import dev.bytekumar.dbosobjects.DurableObject;
import dev.dbos.transact.workflow.Workflow;

public class AccountImpl extends DurableObject implements Account {

  @Override
  @Workflow
  public long depositInTwoParts(long amountCents) {
    long half = amountCents / 2;
    long first = state().get("balance", Long.class, 0L) + half;
    state().set("balance", first);
    dbos().runStep(() -> Ledger.record(objectId(), "part-1", first), "ledger.part-1");

    CrashPoint.maybeCrash("after-part-1");

    long second = state().get("balance", Long.class, 0L) + (amountCents - half);
    state().set("balance", second);
    dbos().runStep(() -> Ledger.record(objectId(), "part-2", second), "ledger.part-2");
    return second;
  }

  @Override
  @Workflow
  public long balance() {
    return state().get("balance", Long.class, 0L);
  }
}
