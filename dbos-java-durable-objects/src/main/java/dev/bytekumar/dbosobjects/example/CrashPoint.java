package dev.bytekumar.dbosobjects.example;

/** Kills the JVM at a named point when DO_CRASH_AT names it. Used by the crash test only. */
public final class CrashPoint {
  private CrashPoint() {}

  public static void maybeCrash(String point) {
    if (point.equals(System.getenv("DO_CRASH_AT"))) {
      System.err.println("CRASH at " + point + " (Runtime.halt, no shutdown hooks)");
      Runtime.getRuntime().halt(137);
    }
  }
}
