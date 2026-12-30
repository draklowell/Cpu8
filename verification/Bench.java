import com.cburch.logisim.Main;
import com.cburch.logisim.circuit.Circuit;
import com.cburch.logisim.circuit.CircuitState;
import com.cburch.logisim.comp.Component;
import com.cburch.logisim.data.BitWidth;
import com.cburch.logisim.data.Value;
import com.cburch.logisim.file.Loader;
import com.cburch.logisim.instance.Instance;
import com.cburch.logisim.instance.InstanceState;
import com.cburch.logisim.instance.StdAttr;
import com.cburch.logisim.proj.Project;
import com.cburch.logisim.std.wiring.Pin;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

/**
 * Drives the pins of one circuit in a Logisim file.
 *
 * <p>Arguments are the circuit file and the circuit name. The first reply lists the pins as
 * KIND:NAME:WIDTH. A "set NAME=HEX ..." request changes inputs, propagates once and replies with
 * the output pins as NAME=BITS, where undriven bits are x and conflicting bits are E. A "reset"
 * request discards the simulation state and has no reply.
 */
public class Bench {
  private final Project project;
  private final Circuit circuit;
  private final Map<String, Instance> inputs = new TreeMap<>();
  private final Map<String, Instance> outputs = new TreeMap<>();
  private CircuitState state;

  private Bench(File file, String name) throws Exception {
    project = new Project(new Loader(null).openLogisimFile(file));
    circuit = project.getLogisimFile().getCircuit(name);
    if (circuit == null) {
      throw new IllegalArgumentException("No circuit " + name + " in " + file);
    }
    for (Component component : circuit.getNonWires()) {
      if (component.getFactory() == Pin.FACTORY) {
        Instance pin = Instance.getInstanceFor(component);
        (Pin.FACTORY.isInputPin(pin) ? inputs : outputs)
            .put(pin.getAttributeValue(StdAttr.LABEL), pin);
      }
    }
    state = new CircuitState(project, circuit);
  }

  private String describePins() {
    List<String> pins = new ArrayList<>();
    inputs.forEach((name, pin) -> pins.add("in:" + name + ":" + width(pin).getWidth()));
    outputs.forEach((name, pin) -> pins.add("out:" + name + ":" + width(pin).getWidth()));
    return String.join(" ", pins);
  }

  private static BitWidth width(Instance pin) {
    return pin.getAttributeValue(StdAttr.WIDTH);
  }

  private String apply(String[] request) {
    for (int i = 1; i < request.length; i++) {
      String[] assignment = request[i].split("=");
      Instance pin = inputs.get(assignment[0]);
      InstanceState pinState = state.getInstanceState(pin);
      long level = Long.parseLong(assignment[1], 16);
      Pin.FACTORY.setValue(pinState, Value.createKnown(width(pin), level));
      pinState.fireInvalidated();
    }
    state.getPropagator().propagate();
    if (state.getPropagator().isOscillating()) {
      return "oscillating";
    }
    List<String> levels = new ArrayList<>();
    outputs.forEach(
        (name, pin) ->
            levels.add(name + "=" + format(Pin.FACTORY.getValue(state.getInstanceState(pin)))));
    return String.join(" ", levels);
  }

  private static String format(Value value) {
    StringBuilder bits = new StringBuilder();
    for (int i = value.getWidth() - 1; i >= 0; i--) {
      Value bit = value.get(i);
      bits.append(bit == Value.TRUE ? '1' : bit == Value.FALSE ? '0' : bit == Value.UNKNOWN ? 'x' : 'E');
    }
    return bits.toString();
  }

  public static void main(String[] args) throws Exception {
    PrintStream replies =
        new PrintStream(new FileOutputStream(FileDescriptor.out), false, StandardCharsets.UTF_8);
    System.setOut(System.err);
    Main.headless = true;

    Bench bench = new Bench(new File(args[0]), args[1]);
    replies.println(bench.describePins());
    replies.flush();

    BufferedReader requests =
        new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
    for (String line = requests.readLine(); line != null; line = requests.readLine()) {
      String[] request = line.trim().split(" ");
      if (request[0].equals("reset")) {
        bench.state = new CircuitState(bench.project, bench.circuit);
        continue;
      }
      replies.println(bench.apply(request));
      if (!requests.ready()) {
        replies.flush();
      }
    }
    System.exit(0);
  }
}
