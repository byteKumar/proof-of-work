package dev.bytekumar.dbosobjects.example;

/**
 * Two runs of this program share one Scout instance through Postgres:
 *
 * <pre>
 *   mvn -q exec:java -Dexec.args="follow 'Postgres performance'"
 *   mvn -q exec:java -Dexec.args="topic"      # a new JVM, same object ID
 * </pre>
 */
public final class ScoutDemo {
  public static void main(String[] args) {
    String cmd = args.length > 0 ? args[0] : "topic";
    try (App app = new App()) {
      Scout scout = app.objects.ref(Scout.class, "daily-reads");
      switch (cmd) {
        case "follow" -> {
          scout.follow(args[1]);
          System.out.println("daily-reads now follows: " + args[1]);
        }
        case "topic" -> System.out.println("daily-reads follows: " + scout.currentTopic());
        case "history" -> app.objects.history(Scout.class, "daily-reads").forEach(w ->
            System.out.println(w.workflowId() + "  " + w.attributes().get("method") + "  " + w.status()));
        default -> throw new IllegalArgumentException("usage: follow <topic> | topic | history");
      }
    }
  }
}
