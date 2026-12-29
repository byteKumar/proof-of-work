package dev.bytekumar.dbosobjects;

import dev.dbos.transact.DBOS;
import dev.dbos.transact.workflow.Workflow;
import java.util.Map;

final class ObjectInvokerImpl implements ObjectInvoker {
  private final DurableObjects registry;

  ObjectInvokerImpl(DurableObjects registry) {
    this.registry = registry;
  }

  @Override
  @Workflow(name = DurableObjects.WORKFLOW_NAME)
  public String invoke(String objectName, String objectId, String method, String argsJson)
      throws Exception {
    // Tag the workflow so every call on one instance can be listed later. This is recorded as a
    // step by DBOS, so it runs once even when the workflow is recovered.
    String wfId = DBOS.workflowId();
    if (wfId != null) {
      registry.dbos().updateWorkflowAttributes(
          wfId, Map.of("objectName", objectName, "objectId", objectId, "method", method));
    }
    return registry.dispatch(objectName, objectId, method, argsJson);
  }
}
