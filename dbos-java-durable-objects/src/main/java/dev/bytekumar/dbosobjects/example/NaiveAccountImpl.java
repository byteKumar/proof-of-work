package dev.bytekumar.dbosobjects.example;

import dev.bytekumar.dbosobjects.DurableObject;
import dev.dbos.transact.workflow.Workflow;
import java.sql.DriverManager;

/**
 * Control case for the tests: the same method, but the balance is read and written with plain
 * JDBC instead of through {@code state()}, so those reads and writes are not checkpointed. After a
 * crash, recovery re-runs the first half and the deposit is applied 1.5 times. The crash test
 * expects this wrong answer here, which shows the test can tell the difference.
 */
public class NaiveAccountImpl extends DurableObject implements NaiveAccount {

  @Override
  @Workflow
  public long depositInTwoParts(long amountCents) {
    long half = amountCents / 2;
    long first = read() + half;
    write(first);
    dbos().runStep(() -> Ledger.record(objectId(), "part-1", first), "ledger.part-1");

    CrashPoint.maybeCrash("after-part-1");

    long second = read() + (amountCents - half);
    write(second);
    dbos().runStep(() -> Ledger.record(objectId(), "part-2", second), "ledger.part-2");
    return second;
  }

  @Override
  @Workflow
  public long balance() {
    return read();
  }

  private long read() {
    try (var c = DriverManager.getConnection(Ledger.url(), Ledger.user(), Ledger.password());
        var s = c.createStatement()) {
      s.execute("CREATE TABLE IF NOT EXISTS naive_balance (object_id text PRIMARY KEY, cents bigint)");
      try (var ps = c.prepareStatement("SELECT cents FROM naive_balance WHERE object_id=?")) {
        ps.setString(1, objectId());
        try (var rs = ps.executeQuery()) {
          return rs.next() ? rs.getLong(1) : 0L;
        }
      }
    } catch (Exception e) {
      throw new IllegalStateException(e);
    }
  }

  private void write(long cents) {
    try (var c = DriverManager.getConnection(Ledger.url(), Ledger.user(), Ledger.password());
        var ps = c.prepareStatement(
            "INSERT INTO naive_balance VALUES (?,?) ON CONFLICT (object_id) DO UPDATE SET cents = EXCLUDED.cents")) {
      ps.setString(1, objectId());
      ps.setLong(2, cents);
      ps.executeUpdate();
    } catch (Exception e) {
      throw new IllegalStateException(e);
    }
  }
}
