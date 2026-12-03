import com.sun.source.tree.ClassTree;
import com.sun.source.tree.MethodTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.TreeScanner;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;

/** Run with a JDK against the original and patched pinned SDK ModalHost sources. */
class CheckModalHost {
    private static String method(Path source, String name) throws Exception {
        var compiler = ToolProvider.getSystemJavaCompiler();
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        var methods = new ArrayList<MethodTree>();
        try (var files = compiler.getStandardFileManager(diagnostics, null, null)) {
            var task = (JavacTask) compiler.getTask(null, files, diagnostics, List.of("-proc:none"),
                    null, files.getJavaFileObjectsFromPaths(List.of(source)));
            for (var unit : task.parse()) {
                new TreeScanner<Void, Void>() {
                    @Override
                    public Void visitClass(ClassTree tree, Void unused) {
                        if (tree.getSimpleName().contentEquals("Container")) {
                            for (var member : tree.getMembers()) {
                                if (member instanceof MethodTree method && method.getName().contentEquals(name)) {
                                    methods.add(method);
                                }
                            }
                        }
                        return super.visitClass(tree, unused);
                    }
                }.scan(unit, null);
            }
        }
        if (diagnostics.getDiagnostics().stream().anyMatch(d -> d.getKind() == Diagnostic.Kind.ERROR)) {
            throw new AssertionError(diagnostics.getDiagnostics());
        }
        if (methods.size() != 1) {
            throw new AssertionError("Expected one Container." + name + ", found " + methods.size());
        }
        return methods.get(0).getBody().toString();
    }

    private static void preservesBody(String actual, String expected, String hook) {
        if (actual.indexOf(hook) < 0 || actual.indexOf(hook) != actual.lastIndexOf(hook)
                || !actual.replace(hook, "").replaceAll("\\s", "").equals(expected.replaceAll("\\s", ""))) {
            throw new AssertionError("Unexpected source change around " + hook);
        }
    }

    public static void main(String[] args) throws Exception {
        Path original = Path.of(args[0]);
        Path patched = Path.of(args[1]);
        String focus = method(patched, "onWindowFocusChanged");
        String reset = "redrawProbe.reset();";
        preservesBody(focus, method(original, "onWindowFocusChanged"), reset);
        if (focus.indexOf(reset) < focus.indexOf("Native.keyReset") || focus.indexOf(reset) > focus.indexOf("else")) {
            throw new AssertionError("The focus reset must follow the existing lost-focus cleanup");
        }
        preservesBody(method(patched, "onDetachedFromWindow"), method(original, "onDetachedFromWindow"), reset);
        preservesBody(method(patched, "dispatchTouchEvent"), method(original, "dispatchTouchEvent"),
                "redrawProbe.observe(ModalHost.this.window(), e);");
        System.out.println("Verified original ModalHost touch, focus, and detach paths");
    }
}
