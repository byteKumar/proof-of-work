package dev.bytekumar.dbosobjects;

import com.fasterxml.jackson.databind.JavaType;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import dev.dbos.transact.DBOS;
import dev.dbos.transact.workflow.ListWorkflowsInput;
import dev.dbos.transact.workflow.WorkflowHandle;
import dev.dbos.transact.workflow.WorkflowStatus;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.lang.reflect.Type;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.stream.Collectors;

/**
 * Durable objects for DBOS Transact Java: entities with an ID, key-value state in Postgres, and
 * methods that run as durable workflows.
 *
 * <pre>{@code
 * var dbos = new DBOS(config);
 * var objects = new DurableObjects(dbos, config.databaseUrl(), config.dbUser(), config.dbPassword());
 * objects.register("Scout", Scout.class, ScoutImpl.class);   // before launch
 * dbos.launch();
 *
 * objects.ref(Scout.class, "daily-reads").follow("Postgres performance");
 * String topic = objects.ref(Scout.class, "daily-reads").currentTopic();  // also after a restart
 * }</pre>
 *
 * <p>A reference is a plain Java proxy of the object's interface. Calling a method on it runs the
 * library's one registered workflow with (object name, object ID, method, JSON arguments), so it
 * works with everything DBOS does for workflows: {@code dbos.startWorkflow(() -> ref.method(..))},
 * workflow IDs through {@code StartWorkflowOptions}, queues, timeouts and recovery.
 */
public final class DurableObjects {
  /** Name of the single workflow this library registers. */
  public static final String WORKFLOW_NAME = "durableObjectInvoke";

  private final DBOS dbos;
  private final StateStore store;
  private final ObjectMapper json = new ObjectMapper();
  private final ObjectInvoker invoker;
  private final Map<String, Registration> byName = new HashMap<>();
  private final Map<Class<?>, Registration> byInterface = new HashMap<>();

  private record Registration(String name, Class<?> iface, Class<? extends DurableObject> impl) {}

  /**
   * Create the registry and register its workflow with DBOS. Call before {@code dbos.launch()}.
   *
   * @param jdbcUrl the DBOS system database URL; state is stored there in schema {@code
   *     dbos_objects}
   */
  public DurableObjects(DBOS dbos, String jdbcUrl, String user, String password, String appName) {
    this.dbos = Objects.requireNonNull(dbos);
    this.store = new StateStore(jdbcUrl, user, password, appName);
    this.invoker = dbos.registerProxy(ObjectInvoker.class, new ObjectInvokerImpl(this));
  }

  /**
   * Register a durable object type. {@code name} must be unique and must stay the same across
   * versions of the application, because it is stored with every workflow that runs on the type.
   */
  public synchronized <I, C extends DurableObject> void register(
      String name, Class<I> iface, Class<C> impl) {
    if (name == null || name.isEmpty()) throw new IllegalArgumentException("object name is empty");
    if (!iface.isInterface()) throw new IllegalArgumentException(iface + " is not an interface");
    if (!iface.isAssignableFrom(impl)) {
      throw new IllegalArgumentException(impl + " does not implement " + iface);
    }
    try {
      impl.getDeclaredConstructor();
    } catch (NoSuchMethodException e) {
      throw new IllegalArgumentException(impl + " needs a no-argument constructor");
    }
    if (byName.containsKey(name)) throw new IllegalArgumentException("duplicate object name " + name);
    if (byInterface.containsKey(iface)) throw new IllegalArgumentException("duplicate interface " + iface);
    var reg = new Registration(name, iface, impl);
    byName.put(name, reg);
    byInterface.put(iface, reg);
  }

  /** A reference to one instance. Instances exist as soon as a method runs or state is written. */
  @SuppressWarnings("unchecked")
  public <I> I ref(Class<I> iface, String objectId) {
    Registration reg = byInterface.get(iface);
    if (reg == null) throw new IllegalArgumentException(iface + " is not a registered durable object");
    if (objectId == null || objectId.isEmpty()) throw new IllegalArgumentException("object ID is empty");
    return (I) Proxy.newProxyInstance(
        iface.getClassLoader(),
        new Class<?>[] {iface},
        (proxy, method, args) -> {
          if (method.getDeclaringClass() == Object.class) {
            return switch (method.getName()) {
              case "toString" -> reg.name() + "(" + objectId + ")";
              case "hashCode" -> Objects.hash(reg.name(), objectId);
              case "equals" -> proxy == args[0];
              default -> throw new UnsupportedOperationException(method.getName());
            };
          }
          String argsJson = json.writeValueAsString(args == null ? new Object[0] : args);
          String result = invoker.invoke(reg.name(), objectId, signature(method), argsJson);
          // Inside dbos.startWorkflow(...) DBOS starts the workflow and the call returns null;
          // the value then comes from the handle (see resultOf).
          if (method.getReturnType() == void.class) return null;
          if (result == null) return zeroOf(method.getReturnType());
          return json.readValue(result, json.constructType(method.getGenericReturnType()));
        });
  }

  /**
   * The typed result of a durable object call started with {@code dbos.startWorkflow(...)} or
   * enqueued: the workflow itself returns the value as JSON, so decode it here.
   */
  public <T> T resultOf(WorkflowHandle<?, ?> handle, Class<T> type) throws Exception {
    Object raw = handle.getResult();
    if (raw == null) return null;
    return json.readValue(raw.toString(), type);
  }

  /** Same as {@link #resultOf(WorkflowHandle, Class)}, by workflow ID. */
  public <T> T resultOf(String workflowId, Class<T> type) throws Exception {
    return resultOf(dbos.retrieveWorkflow(workflowId), type);
  }

  private static Object zeroOf(Class<?> t) {
    if (!t.isPrimitive()) return null;
    if (t == boolean.class) return false;
    if (t == char.class) return '\0';
    if (t == long.class) return 0L;
    if (t == double.class) return 0d;
    if (t == float.class) return 0f;
    if (t == short.class) return (short) 0;
    if (t == byte.class) return (byte) 0;
    return 0;
  }

  /** State of one instance, for use outside workflows (for example in an HTTP handler). */
  public ObjectState state(Class<?> iface, String objectId) {
    Registration reg = byInterface.get(iface);
    if (reg == null) throw new IllegalArgumentException(iface + " is not a registered durable object");
    return new ObjectState(store, dbos, json, reg.name(), objectId);
  }

  /** Every workflow that has run on one instance, newest first. */
  public List<WorkflowStatus> history(Class<?> iface, String objectId) {
    Registration reg = byInterface.get(iface);
    if (reg == null) throw new IllegalArgumentException(iface + " is not a registered durable object");
    return dbos.listWorkflows(new ListWorkflowsInput()
        .withWorkflowName(List.of(WORKFLOW_NAME))
        .withAttributes(Map.of("objectName", reg.name(), "objectId", objectId))
        .withSortDesc(true));
  }

  DBOS dbos() {
    return dbos;
  }

  /** Runs inside the workflow: build the instance, decode arguments, call the method. */
  String dispatch(String objectName, String objectId, String signature, String argsJson)
      throws Exception {
    Registration reg = byName.get(objectName);
    if (reg == null) throw new IllegalStateException("no durable object registered as " + objectName);
    Method target = findMethod(reg.iface(), signature);
    ArrayNode raw = (ArrayNode) json.readTree(argsJson);
    Type[] types = target.getGenericParameterTypes();
    if (raw.size() != types.length) {
      throw new IllegalStateException("argument count mismatch for " + signature);
    }
    Object[] args = new Object[types.length];
    for (int i = 0; i < types.length; i++) {
      JavaType t = json.constructType(types[i]);
      args[i] = json.treeToValue(raw.get(i), t);
    }
    DurableObject instance = reg.impl().getDeclaredConstructor().newInstance();
    instance.bind(objectName, objectId, new ObjectState(store, dbos, json, objectName, objectId), dbos);
    Object out;
    try {
      out = target.invoke(instance, args);
    } catch (InvocationTargetException e) {
      Throwable cause = e.getCause();
      if (cause instanceof Exception ex) throw ex;
      if (cause instanceof Error err) throw err;
      throw e;
    }
    return target.getReturnType() == void.class ? null : json.writeValueAsString(out);
  }

  static String signature(Method m) {
    return m.getName() + "(" + Arrays.stream(m.getParameterTypes())
        .map(Class::getName)
        .collect(Collectors.joining(",")) + ")";
  }

  private static Method findMethod(Class<?> iface, String signature) {
    for (Method m : iface.getMethods()) {
      if (signature(m).equals(signature)) return m;
    }
    throw new IllegalStateException(iface.getName() + " has no method " + signature);
  }
}
