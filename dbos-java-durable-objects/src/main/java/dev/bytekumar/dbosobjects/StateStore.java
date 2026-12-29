package dev.bytekumar.dbosobjects;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Plain JDBC access to the state table. One row per (application, object name, object ID, key).
 *
 * <p>The table lives in its own schema in the DBOS system database, next to DBOS's tables, so a
 * state write and the step checkpoint that records it use the same Postgres.
 */
final class StateStore {
  static final String SCHEMA = "dbos_objects";

  private final String url;
  private final String user;
  private final String password;
  private final String appName;

  StateStore(String url, String user, String password, String appName) {
    this.url = url;
    this.user = user;
    this.password = password;
    this.appName = appName;
  }

  private volatile boolean migrated;

  /** Create the schema and table on first use: DBOS creates the database itself at launch. */
  private void ensureTable(Connection c) throws SQLException {
    if (migrated) return;
    synchronized (this) {
      if (migrated) return;
      migrateOn(c);
      migrated = true;
    }
  }

  private void migrateOn(Connection conn) throws SQLException {
    Work<Void> w = c -> {
      try (Statement s = c.createStatement()) {
        s.execute("CREATE SCHEMA IF NOT EXISTS " + SCHEMA);
        s.execute(
            "CREATE TABLE IF NOT EXISTS " + SCHEMA + ".object_state ("
                + " application_name text NOT NULL,"
                + " object_name text NOT NULL,"
                + " object_id text NOT NULL,"
                + " key text NOT NULL,"
                + " value jsonb NOT NULL,"
                + " updated_at timestamptz NOT NULL DEFAULT now(),"
                + " PRIMARY KEY (application_name, object_name, object_id, key))");
      }
      return null;
    };
    w.run(conn);
  }

  String get(String name, String id, String key) {
    return exec(c -> {
      try (PreparedStatement ps = c.prepareStatement(
          "SELECT value::text FROM " + SCHEMA + ".object_state"
              + " WHERE application_name=? AND object_name=? AND object_id=? AND key=?")) {
        bind(ps, name, id);
        ps.setString(4, key);
        try (ResultSet rs = ps.executeQuery()) {
          return rs.next() ? rs.getString(1) : null;
        }
      }
    });
  }

  Map<String, String> getMany(String name, String id, List<String> keys) {
    return exec(c -> {
      try (PreparedStatement ps = c.prepareStatement(
          "SELECT key, value::text FROM " + SCHEMA + ".object_state"
              + " WHERE application_name=? AND object_name=? AND object_id=? AND key = ANY(?)"
              + " ORDER BY key")) {
        bind(ps, name, id);
        ps.setArray(4, c.createArrayOf("text", keys.toArray()));
        Map<String, String> out = new LinkedHashMap<>();
        try (ResultSet rs = ps.executeQuery()) {
          while (rs.next()) out.put(rs.getString(1), rs.getString(2));
        }
        return out;
      }
    });
  }

  void set(String name, String id, String key, String jsonValue) {
    setMany(name, id, Map.of(key, jsonValue));
  }

  void setMany(String name, String id, Map<String, String> values) {
    exec(c -> {
      c.setAutoCommit(false);
      try (PreparedStatement ps = c.prepareStatement(
          "INSERT INTO " + SCHEMA + ".object_state"
              + " (application_name, object_name, object_id, key, value, updated_at)"
              + " VALUES (?,?,?,?,?::jsonb, now())"
              + " ON CONFLICT (application_name, object_name, object_id, key)"
              + " DO UPDATE SET value = EXCLUDED.value, updated_at = now()")) {
        for (var e : values.entrySet()) {
          bind(ps, name, id);
          ps.setString(4, e.getKey());
          ps.setString(5, e.getValue());
          ps.addBatch();
        }
        ps.executeBatch();
        c.commit();
      } catch (SQLException e) {
        c.rollback();
        throw e;
      }
      return null;
    });
  }

  void clear(String name, String id, String key) {
    exec(c -> {
      try (PreparedStatement ps = c.prepareStatement(
          "DELETE FROM " + SCHEMA + ".object_state"
              + " WHERE application_name=? AND object_name=? AND object_id=? AND key=?")) {
        bind(ps, name, id);
        ps.setString(4, key);
        ps.executeUpdate();
      }
      return null;
    });
  }

  void clearAll(String name, String id) {
    exec(c -> {
      try (PreparedStatement ps = c.prepareStatement(
          "DELETE FROM " + SCHEMA + ".object_state"
              + " WHERE application_name=? AND object_name=? AND object_id=?")) {
        bind(ps, name, id);
        ps.executeUpdate();
      }
      return null;
    });
  }

  List<String> keys(String name, String id) {
    return exec(c -> {
      try (PreparedStatement ps = c.prepareStatement(
          "SELECT key FROM " + SCHEMA + ".object_state"
              + " WHERE application_name=? AND object_name=? AND object_id=? ORDER BY key")) {
        bind(ps, name, id);
        List<String> out = new ArrayList<>();
        try (ResultSet rs = ps.executeQuery()) {
          while (rs.next()) out.add(rs.getString(1));
        }
        return out;
      }
    });
  }

  private void bind(PreparedStatement ps, String name, String id) throws SQLException {
    ps.setString(1, appName);
    ps.setString(2, name);
    ps.setString(3, id);
  }

  private interface Work<T> {
    T run(Connection c) throws SQLException;
  }

  private <T> T exec(Work<T> work) {
    try (Connection c = DriverManager.getConnection(url, user, password)) {
      ensureTable(c);
      return work.run(c);
    } catch (SQLException e) {
      throw new IllegalStateException("durable object state: " + e.getMessage(), e);
    }
  }
}
