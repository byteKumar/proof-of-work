package dev.bytekumar.dbosobjects.example;

import dev.bytekumar.dbosobjects.DurableObjects;
import dev.dbos.transact.DBOS;
import dev.dbos.transact.config.DBOSConfig;

/** Wires DBOS, the durable objects registry and the two example types. */
public final class App implements AutoCloseable {
  public static final String APP_NAME = "durable-objects-demo";

  public final DBOS dbos;
  public final DurableObjects objects;

  public App() {
    DBOSConfig config = DBOSConfig.defaults(APP_NAME)
        .withDatabaseUrl(Ledger.url())
        .withDbUser(Ledger.user())
        .withDbPassword(Ledger.password())
        .withAppVersion("demo-1");
    dbos = new DBOS(config);
    objects = new DurableObjects(dbos, Ledger.url(), Ledger.user(), Ledger.password(), APP_NAME);
    objects.register("Scout", Scout.class, ScoutImpl.class);
    objects.register("Account", Account.class, AccountImpl.class);
    objects.register("NaiveAccount", NaiveAccount.class, NaiveAccountImpl.class);
    dbos.launch(); // recovers any workflow a crashed process left unfinished
  }

  @Override
  public void close() {
    dbos.close();
  }
}
