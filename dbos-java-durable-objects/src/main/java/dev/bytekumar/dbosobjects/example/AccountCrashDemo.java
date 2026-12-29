package dev.bytekumar.dbosobjects.example;

import dev.dbos.transact.StartWorkflowOptions;

/**
 * Phase "start": deposit on account acct-1 with a fixed workflow ID. With DO_CRASH_AT=after-part-1
 * the JVM dies halfway through the method. Phase "recover": a fresh JVM launches DBOS, which
 * recovers the unfinished call on the same instance, and prints the result and the ledger.
 *
 * <p>Arguments: phase [objectId] [workflowId] [naive]. "naive" runs the control type that keeps
 * its balance outside {@code state()}.
 */
public final class AccountCrashDemo {
  public static final String WORKFLOW_ID = "deposit-acct-1-0001";

  public static void main(String[] args) throws Exception {
    String phase = args.length > 0 ? args[0] : "start";
    String objectId = args.length > 1 ? args[1] : "acct-1";
    String wfId = args.length > 2 ? args[2] : WORKFLOW_ID;
    boolean naive = args.length > 3 && args[3].equals("naive");
    try (App app = new App()) {
      if (phase.equals("start")) {
        var handle = naive
            ? app.dbos.startWorkflow(
                () -> app.objects.ref(NaiveAccount.class, objectId).depositInTwoParts(1000L),
                new StartWorkflowOptions(wfId))
            : app.dbos.startWorkflow(
                () -> app.objects.ref(Account.class, objectId).depositInTwoParts(1000L),
                new StartWorkflowOptions(wfId));
        System.out.println("result " + app.objects.resultOf(handle, Long.class));
      } else {
        Long result = app.objects.resultOf(wfId, Long.class);
        System.out.println("recovered result " + result);
      }
      long balance = naive
          ? app.objects.ref(NaiveAccount.class, objectId).balance()
          : app.objects.state(Account.class, objectId).get("balance", Long.class, 0L);
      System.out.println("balance " + balance);
      System.out.println("ledger " + Ledger.entries(objectId));
    }
  }
}
