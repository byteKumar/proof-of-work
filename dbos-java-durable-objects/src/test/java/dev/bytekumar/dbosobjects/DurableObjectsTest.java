package dev.bytekumar.dbosobjects;

import static org.junit.jupiter.api.Assertions.*;

import dev.bytekumar.dbosobjects.example.Account;
import dev.bytekumar.dbosobjects.example.AccountCrashDemo;
import dev.bytekumar.dbosobjects.example.App;
import dev.bytekumar.dbosobjects.example.Ledger;
import dev.bytekumar.dbosobjects.example.NaiveAccount;
import dev.bytekumar.dbosobjects.example.Scout;
import dev.dbos.transact.StartWorkflowOptions;
import dev.dbos.transact.workflow.StepInfo;
import java.io.File;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;

/** Runs against a real Postgres: DBOS_SYSTEM_JDBC_URL, PGUSER, PGPASSWORD (see README). */
class DurableObjectsTest {
  private static String uid(String prefix) {
    return prefix + "-" + UUID.randomUUID().toString().substring(0, 8);
  }

  @Test
  void stateSurvivesARestartOfTheApplication() {
    String id = uid("scout");
    try (App first = new App()) {
      Scout s = first.objects.ref(Scout.class, id);
      assertEquals("Postgres", s.currentTopic(), "default before any write");
      s.follow("Postgres performance");
      assertEquals(1, s.save("Faster joins"));
      assertEquals(2, s.save("Vacuum, explained"));
    }
    try (App second = new App()) { // a new DBOS instance, same Postgres
      Scout s = second.objects.ref(Scout.class, id);
      assertEquals("Postgres performance", s.currentTopic());
      assertEquals(List.of("Faster joins", "Vacuum, explained"), s.saved());
    }
  }

  @Test
  void eachStateCallInsideAMethodIsACheckpointedStep() throws Exception {
    String id = uid("scout");
    try (App app = new App()) {
      String wfId = uid("wf");
      var h = app.dbos.startWorkflow(() -> app.objects.ref(Scout.class, id).save("one"),
          new StartWorkflowOptions(wfId));
      assertEquals(1, app.objects.resultOf(h, Integer.class));
      List<String> names = app.dbos.listWorkflowSteps(wfId).stream()
          .map(StepInfo::functionName).toList();
      assertEquals(List.of("DBOS.updateWorkflowAttributes", "state.get:saved", "state.set:saved"), names);
    }
  }

  @Test
  void instancesAreIsolatedAndTheStateApiWorksOutsideWorkflows() {
    String a = uid("acct"), b = uid("acct");
    try (App app = new App()) {
      ObjectState sa = app.objects.state(Account.class, a);
      ObjectState sb = app.objects.state(Account.class, b);
      sa.setMany(Map.of("balance", 700L, "owner", "ada", "currency", "USD"));
      sb.set("balance", 5L);
      assertEquals(List.of("balance", "currency", "owner"), sa.keys(), "sorted keys");
      assertEquals(700L, app.objects.ref(Account.class, a).balance());
      assertEquals(5L, app.objects.ref(Account.class, b).balance());
      assertEquals(Map.of("balance", 700, "owner", "ada"), sa.getMany(List.of("owner", "balance", "missing")));
      sa.clear("owner");
      assertEquals(List.of("balance", "currency"), sa.keys());
      sa.clearAll();
      assertEquals(List.of(), sa.keys());
      assertEquals(5L, sb.get("balance", Long.class, 0L), "other instance untouched");
      assertThrows(IllegalArgumentException.class, () -> sa.set("", 1));
    }
  }

  @Test
  void historyListsEveryCallOnOneInstance() {
    String id = uid("scout");
    try (App app = new App()) {
      Scout s = app.objects.ref(Scout.class, id);
      s.follow("a");
      s.follow("b");
      s.currentTopic();
      app.objects.ref(Scout.class, uid("other")).follow("c");
      var methods = app.objects.history(Scout.class, id).stream()
          .map(w -> String.valueOf(w.attributes().get("method"))).toList();
      assertEquals(3, methods.size());
      assertEquals(Set.of("follow(java.lang.String)", "currentTopic()"), Set.copyOf(methods));
    }
  }

  @Test
  void registrationRejectsBadTypes() {
    try (App app = new App()) {
      assertThrows(IllegalArgumentException.class,
          () -> app.objects.register("Scout", Scout.class, dev.bytekumar.dbosobjects.example.ScoutImpl.class));
      assertThrows(IllegalArgumentException.class,
          () -> app.objects.ref(Runnable.class, "x"));
    }
  }

  // ---- crash and recovery, in a second JVM ----

  private static int runChild(String... args) throws Exception {
    List<String> cmd = new ArrayList<>(List.of(
        System.getProperty("java.home") + File.separator + "bin" + File.separator + "java",
        "-cp", System.getProperty("java.class.path"),
        AccountCrashDemo.class.getName()));
    cmd.addAll(List.of(args));
    File log = Files.createTempFile("child", ".log").toFile();
    ProcessBuilder pb = new ProcessBuilder(cmd).redirectErrorStream(true).redirectOutput(log);
    pb.environment().put("DO_CRASH_AT", "after-part-1");
    Process p = pb.start();
    assertTrue(p.waitFor(90, TimeUnit.SECONDS), "child JVM finished");
    String out = Files.readString(log.toPath());
    assertTrue(out.contains("CRASH at after-part-1"), "child crashed where expected:\n" + out);
    return p.exitValue();
  }

  @Test
  void aCallInterruptedByACrashFinishesOnceOnTheSameInstance() throws Exception {
    String id = uid("acct"), wf = uid("deposit");
    assertEquals(137, runChild("start", id, wf));
    assertEquals(List.of("part-1=500"), Ledger.entries(id), "first half ran before the crash");
    try (App app = new App()) { // launch() recovers the pending call
      assertEquals(1000L, app.objects.resultOf(wf, Long.class));
      assertEquals(1000L, app.objects.ref(Account.class, id).balance());
    }
    assertEquals(List.of("part-1=500", "part-2=1000"), Ledger.entries(id),
        "the first half's side effect was not repeated");
  }

  @Test
  void controlWithoutCheckpointedStateDoubleAppliesAfterTheSameCrash() throws Exception {
    // Known-bad case: proves the crash test above would catch a double apply.
    String id = uid("naive"), wf = uid("deposit");
    assertEquals(137, runChild("start", id, wf, "naive"));
    try (App app = new App()) {
      app.objects.resultOf(wf, Long.class);
      assertEquals(1500L, app.objects.ref(NaiveAccount.class, id).balance(),
          "unchecked state re-applies the first half on recovery");
    }
  }
}
