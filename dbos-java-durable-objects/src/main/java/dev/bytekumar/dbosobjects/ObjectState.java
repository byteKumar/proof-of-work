package dev.bytekumar.dbosobjects;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JavaType;
import com.fasterxml.jackson.databind.ObjectMapper;
import dev.dbos.transact.DBOS;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.function.Supplier;

/**
 * Key-value state of one durable object instance, stored in Postgres.
 *
 * <p>Inside a workflow, every call is run as a DBOS step, so on recovery the workflow sees the
 * same values it saw before the crash and a write is not repeated. Inside a step, the call is part
 * of that step. Outside any workflow (an HTTP handler, a test), the call goes straight to Postgres.
 *
 * <p>Values are stored as JSON (Jackson), so any Jackson-serializable value works.
 */
public final class ObjectState {
  private final StateStore store;
  private final DBOS dbos;
  private final ObjectMapper json;
  private final String objectName;
  private final String objectId;

  ObjectState(StateStore store, DBOS dbos, ObjectMapper json, String objectName, String objectId) {
    this.store = store;
    this.dbos = dbos;
    this.json = json;
    this.objectName = objectName;
    this.objectId = objectId;
  }

  /** The value under {@code key}, or empty if there is none. */
  public <T> Optional<T> get(String key, Class<T> type) {
    checkKey(key);
    String raw = durably("state.get:" + key, () -> store.get(objectName, objectId, key));
    return Optional.ofNullable(raw).map(r -> decode(r, json.constructType(type)));
  }

  /** The value under {@code key}, for generic types such as {@code List<String>}. */
  public <T> Optional<T> get(String key, TypeReference<T> type) {
    checkKey(key);
    String raw = durably("state.get:" + key, () -> store.get(objectName, objectId, key));
    return Optional.ofNullable(raw).map(r -> decode(r, json.constructType(type)));
  }

  /** The value under {@code key}, or {@code fallback} if there is none. */
  public <T> T get(String key, Class<T> type, T fallback) {
    return get(key, type).orElse(fallback);
  }

  /**
   * The values stored under {@code keys}, read in one statement (one point in time). Keys with no
   * value are left out. Values come back as JSON trees' natural Java types (Map, List, String,
   * Integer, ...).
   */
  public Map<String, Object> getMany(Collection<String> keys) {
    keys.forEach(ObjectState::checkKey);
    List<String> sorted = keys.stream().distinct().sorted().toList();
    Map<String, String> raw =
        durablyMap(
            "state.getMany:" + String.join(",", sorted),
            () -> store.getMany(objectName, objectId, sorted));
    Map<String, Object> out = new LinkedHashMap<>();
    raw.forEach((k, v) -> out.put(k, decode(v, json.constructType(Object.class))));
    return out;
  }

  /** Store {@code value} under {@code key}, replacing any previous value. */
  public void set(String key, Object value) {
    checkKey(key);
    String raw = encode(value);
    durably("state.set:" + key, () -> {
      store.set(objectName, objectId, key, raw);
      return "ok";
    });
  }

  /** Store every entry in one transaction, so readers see all of them or none. */
  public void setMany(Map<String, ?> values) {
    values.keySet().forEach(ObjectState::checkKey);
    Map<String, String> raw = new LinkedHashMap<>();
    values.forEach((k, v) -> raw.put(k, encode(v)));
    durably("state.setMany:" + String.join(",", raw.keySet().stream().sorted().toList()), () -> {
      store.setMany(objectName, objectId, raw);
      return "ok";
    });
  }

  /** Remove the value under {@code key}, if any. */
  public void clear(String key) {
    checkKey(key);
    durably("state.clear:" + key, () -> {
      store.clear(objectName, objectId, key);
      return "ok";
    });
  }

  /** Remove all of this instance's state. */
  public void clearAll() {
    durably("state.clearAll", () -> {
      store.clearAll(objectName, objectId);
      return "ok";
    });
  }

  /** The keys that have values, in sorted order. */
  public List<String> keys() {
    String raw =
        durably("state.keys", () -> encode(store.keys(objectName, objectId)));
    return decode(raw, json.getTypeFactory().constructCollectionType(List.class, String.class));
  }

  // ---- internals ----

  private String durably(String stepName, Supplier<String> op) {
    if (DBOS.inWorkflow() && !DBOS.inStep()) {
      // The step's output is checkpointed, so a recovered workflow reads the same value.
      return dbos.runStep(op::get, stepName);
    }
    return op.get();
  }

  private Map<String, String> durablyMap(String stepName, Supplier<Map<String, String>> op) {
    String raw = durably(stepName, () -> encode(op.get()));
    return decode(raw, json.getTypeFactory().constructMapType(LinkedHashMap.class, String.class, String.class));
  }

  private String encode(Object value) {
    try {
      return json.writeValueAsString(value);
    } catch (Exception e) {
      throw new IllegalArgumentException("value is not JSON-serializable: " + e.getMessage(), e);
    }
  }

  private <T> T decode(String raw, JavaType type) {
    try {
      return json.readValue(raw, type);
    } catch (Exception e) {
      throw new IllegalStateException("stored value does not match " + type + ": " + e.getMessage(), e);
    }
  }

  private static void checkKey(String key) {
    if (key == null || key.isEmpty()) {
      throw new IllegalArgumentException("state keys must be non-empty strings");
    }
  }
}
