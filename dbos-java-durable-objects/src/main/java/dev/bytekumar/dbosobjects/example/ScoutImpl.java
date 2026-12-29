package dev.bytekumar.dbosobjects.example;

import com.fasterxml.jackson.core.type.TypeReference;
import dev.bytekumar.dbosobjects.DurableObject;
import dev.dbos.transact.workflow.Workflow;
import java.util.ArrayList;
import java.util.List;

public class ScoutImpl extends DurableObject implements Scout {
  private static final TypeReference<List<String>> LIST = new TypeReference<>() {};

  @Override
  @Workflow
  public void follow(String topic) {
    state().set("topic", topic);
  }

  @Override
  @Workflow
  public String currentTopic() {
    return state().get("topic", String.class, "Postgres");
  }

  @Override
  @Workflow
  public int save(String title) {
    List<String> items = new ArrayList<>(state().get("saved", LIST).orElse(List.of()));
    items.add(title);
    state().set("saved", items);
    return items.size();
  }

  @Override
  @Workflow
  public List<String> saved() {
    return state().get("saved", LIST).orElse(List.of());
  }
}
