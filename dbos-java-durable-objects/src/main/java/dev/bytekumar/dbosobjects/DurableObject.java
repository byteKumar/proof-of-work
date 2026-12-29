package dev.bytekumar.dbosobjects;

import dev.dbos.transact.DBOS;

/**
 * Base class for a durable object: an addressable entity whose state lives in Postgres and whose
 * methods run as DBOS workflows.
 *
 * <p>Subclasses need a public no-argument constructor. The library builds a fresh instance for
 * every method call (including recovery), so keep live clients in fields and data in {@link
 * #state()}.
 */
public abstract class DurableObject {
  private String objectName;
  private String objectId;
  private ObjectState state;
  private DBOS dbos;

  final void bind(String objectName, String objectId, ObjectState state, DBOS dbos) {
    this.objectName = objectName;
    this.objectId = objectId;
    this.state = state;
    this.dbos = dbos;
  }

  /** The object type's registered name, e.g. "Scout". */
  protected final String objectName() {
    return objectName;
  }

  /** This instance's ID, e.g. "daily-reads". */
  protected final String objectId() {
    return objectId;
  }

  /** This instance's key-value state. Calls made inside the method are checkpointed as steps. */
  protected final ObjectState state() {
    return state;
  }

  /** The DBOS instance, for steps ({@code dbos().runStep(...)}), sleeps, events and so on. */
  protected final DBOS dbos() {
    return dbos;
  }
}
