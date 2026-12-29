package dev.bytekumar.dbosobjects;

/**
 * The one workflow this library registers with DBOS. Every durable object method call is a call
 * to {@link #invoke}, so DBOS checkpoints the object name, object ID, method and arguments as the
 * workflow's inputs, and a recovered workflow lands on the right instance.
 */
public interface ObjectInvoker {
  String invoke(String objectName, String objectId, String method, String argsJson) throws Exception;
}
