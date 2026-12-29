package dev.bytekumar.dbosobjects.example;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.util.ArrayList;
import java.util.List;

/** An external side effect (a row per call) so tests can count how often a step really ran. */
public final class Ledger {
  private Ledger() {}

  public static String url() {
    return System.getenv().getOrDefault("DBOS_SYSTEM_JDBC_URL", "jdbc:postgresql://localhost:5432/dbos_objects_demo");
  }

  public static String user() {
    return System.getenv().getOrDefault("PGUSER", "postgres");
  }

  public static String password() {
    return System.getenv().getOrDefault("PGPASSWORD", "");
  }

  private static Connection conn() throws SQLException {
    Connection c = DriverManager.getConnection(url(), user(), password());
    try (var s = c.createStatement()) {
      s.execute("CREATE TABLE IF NOT EXISTS demo_ledger (id bigserial PRIMARY KEY, object_id text, entry text, balance bigint)");
    }
    return c;
  }

  public static void record(String objectId, String entry, long balance) {
    try (Connection c = conn();
        PreparedStatement ps = c.prepareStatement("INSERT INTO demo_ledger (object_id, entry, balance) VALUES (?,?,?)")) {
      ps.setString(1, objectId);
      ps.setString(2, entry);
      ps.setLong(3, balance);
      ps.executeUpdate();
    } catch (SQLException e) {
      throw new IllegalStateException(e);
    }
  }

  public static List<String> entries(String objectId) {
    try (Connection c = conn();
        PreparedStatement ps = c.prepareStatement("SELECT entry, balance FROM demo_ledger WHERE object_id=? ORDER BY id")) {
      ps.setString(1, objectId);
      List<String> out = new ArrayList<>();
      try (ResultSet rs = ps.executeQuery()) {
        while (rs.next()) out.add(rs.getString(1) + "=" + rs.getLong(2));
      }
      return out;
    } catch (SQLException e) {
      throw new IllegalStateException(e);
    }
  }
}
