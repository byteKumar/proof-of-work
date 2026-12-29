package dev.bytekumar.dbosobjects.example;

import java.util.List;

/** The "Durable Scouts" shape from the DBOS docs, in Java. */
public interface Scout {
  void follow(String topic);

  String currentTopic();

  /** Save a reading-list item and return how many the scout has saved. */
  int save(String title);

  List<String> saved();
}
