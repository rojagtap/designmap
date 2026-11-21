import com.github.javaparser.*;
import com.github.javaparser.ast.*;
import com.github.javaparser.ast.body.*;
import com.github.javaparser.ast.expr.*;
import com.github.javaparser.ast.stmt.*;
import com.github.javaparser.ast.type.*;
import com.github.javaparser.printer.configuration.PrettyPrinterConfiguration;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Collectors;

/** Exact syntax facts. No reflection, runtime classpath or semantic guessing. */
public class Extract {
    static final PrettyPrinterConfiguration PRINT = new PrettyPrinterConfiguration().setPrintComments(false);
    static String text(Node n) { return n.toString(PRINT); }
    static class Unit {
        CompilationUnit tree;
        String id, pkg, file;
        boolean proposal;
        Map<String, Set<String>> imports = new HashMap<>();
        List<String> stars = new ArrayList<>();
    }
    final TreeMap<String, Unit> units = new TreeMap<>();
    final TreeMap<String, Map<String, Object>> elements = new TreeMap<>();
    final Map<String, TypeDeclaration<?>> types = new HashMap<>();
    final IdentityHashMap<Node, String> ids = new IdentityHashMap<>();
    final IdentityHashMap<Node, Unit> owners = new IdentityHashMap<>();
    final TreeSet<String> edges = new TreeSet<>();
    final TreeSet<String> proposalModules = new TreeSet<>();
    static String qualify(String prefix, String name) { return prefix.isEmpty() ? name : prefix + "." + name; }
    void edge(String src, String kind, String dst) { edges.add(src + "\t" + kind + "\t" + dst); }
    List<String> decorators(Node n) {
        List<String> result = new ArrayList<>();
        if (n instanceof com.github.javaparser.ast.nodeTypes.NodeWithAnnotations<?> a)
            a.getAnnotations().forEach(item -> result.add(text(item)));
        if (n instanceof com.github.javaparser.ast.nodeTypes.NodeWithModifiers<?> m)
            m.getModifiers().forEach(item -> result.add(item.getKeyword().asString()));
        return result;
    }
    void element(String id, String kind, Node n, Unit u, String signature, boolean abs, String parent) {
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("id", id); e.put("kind", kind); e.put("file", u.file);
        e.put("line", kind.equals("module") ? 1 : n.getBegin().map(p -> p.line).orElse(0));
        e.put("signature", signature); e.put("bases", new ArrayList<String>());
        e.put("decorators", decorators(n)); e.put("abstract", abs);
        if (elements.putIfAbsent(id, e) != null) throw new IllegalArgumentException("duplicate element: " + id);
        ids.put(n, id); owners.put(n, u);
        if (parent != null) edge(parent, "contains", id);
    }
    String parameters(CallableDeclaration<?> n) {
        return n.getParameters().stream().map(Extract::text).collect(Collectors.joining(", ", "(", ")"));
    }
    String methodId(CallableDeclaration<?> n, String parent, long count) {
        String name = n instanceof ConstructorDeclaration ? "<init>" : n.getNameAsString();
        if (count > 1) name += n.getParameters().stream()
            .map(p -> text(p.getType()) + (p.isVarArgs() ? "..." : ""))
            .collect(Collectors.joining(",", "(", ")"));
        return qualify(parent, name);
    }
    void collect(TypeDeclaration<?> n, String parent, Unit u) {
        String id = qualify(parent, n.getNameAsString());
        boolean abs = n instanceof AnnotationDeclaration || n instanceof ClassOrInterfaceDeclaration c && (c.isInterface() || c.isAbstract());
        element(id, "class", n, u, "", abs, ids.get(n.getParentNode().orElse(u.tree)));
        types.put(id, n);
        if (n instanceof com.github.javaparser.ast.nodeTypes.NodeWithTypeParameters<?> p && !p.getTypeParameters().isEmpty())
            elements.get(id).put("signature", p.getTypeParameters().stream().map(Extract::text).collect(Collectors.joining(", ", "<", ">")));
        @SuppressWarnings("unchecked") List<String> dec = (List<String>) elements.get(id).get("decorators");
        if (n instanceof ClassOrInterfaceDeclaration c && c.isInterface()) dec.add("interface");
        if (n instanceof EnumDeclaration) dec.add("enum");
        if (n instanceof RecordDeclaration r) { dec.add("record"); elements.get(id).put("signature", elements.get(id).get("signature") + r.getParameters().stream().map(Extract::text).collect(Collectors.joining(", ", "(", ")"))); }
        if (n instanceof AnnotationDeclaration) dec.add("@interface");
        for (BodyDeclaration<?> member : n.getMembers()) {
            if (member instanceof TypeDeclaration<?> nested) collect(nested, id, u);
            else if (member instanceof CallableDeclaration<?> callable) {
                long count = n.getMembers().stream().filter(b -> b instanceof CallableDeclaration<?> c &&
                    (c instanceof ConstructorDeclaration ? "<init>" : c.getNameAsString()).equals(
                    callable instanceof ConstructorDeclaration ? "<init>" : callable.getNameAsString())).count();
                boolean otherMember = n.getMembers().stream().anyMatch(b ->
                    b instanceof FieldDeclaration f && f.getVariables().stream().anyMatch(v -> v.getNameAsString().equals(callable.getNameAsString())) ||
                    b instanceof TypeDeclaration<?> t && t.getNameAsString().equals(callable.getNameAsString()));
                if (otherMember) count = Math.max(count, 2);
                String signature = parameters(callable) + " -> " + (callable instanceof MethodDeclaration m ? text(m.getType()) : "void");
                if (!callable.getTypeParameters().isEmpty()) signature = callable.getTypeParameters().stream().map(Extract::text).collect(Collectors.joining(", ", "<", "> ")) + signature;
                if (!callable.getThrownExceptions().isEmpty()) signature += " throws " + callable.getThrownExceptions().stream().map(Extract::text).collect(Collectors.joining(", "));
                element(methodId(callable, id, count), "method", callable, u, signature,
                    callable instanceof MethodDeclaration m && (m.isAbstract() || (n instanceof ClassOrInterfaceDeclaration c && c.isInterface() && m.getBody().isEmpty())), id);
            } else if (member instanceof FieldDeclaration f) {
                for (VariableDeclarator v : f.getVariables()) {
                    element(qualify(id, v.getNameAsString()), "attribute", v, u, text(v.getType()), false, id);
                    elements.get(ids.get(v)).put("decorators", decorators(f));
                }
            } else if (member instanceof AnnotationMemberDeclaration a) {
                element(qualify(id, a.getNameAsString()), "method", a, u, "() -> " + text(a.getType()) + a.getDefaultValue().map(v -> " default " + text(v)).orElse(""), true, id);
            } else if (member instanceof CompactConstructorDeclaration c) {
                RecordDeclaration r = (RecordDeclaration)n;
                element(qualify(id, "<init>"), "method", c, u, r.getParameters().stream().map(Extract::text).collect(Collectors.joining(", ", "(", ") -> void")), false, id);
            }
        }
    }
    boolean typeParameter(String name, Node at) {
        for (Node p = at; p != null; p = p.getParentNode().orElse(null))
            if (p instanceof com.github.javaparser.ast.nodeTypes.NodeWithTypeParameters<?> t && t.getTypeParameters().stream().anyMatch(x -> x.getNameAsString().equals(name))) return true;
        return false;
    }
    String resolve(String name, Node at, Unit u) {
        if (typeParameter(name, at)) return null;
        for (Node p = at; p != null; p = p.getParentNode().orElse(null)) {
            if (p instanceof BlockStmt block) {
                for (Statement statement : block.getStatements()) {
                    if (statement instanceof LocalClassDeclarationStmt local &&
                        local.getClassDeclaration().getNameAsString().equals(name.split("\\.")[0]) &&
                        local.getBegin().orElseThrow().compareTo(at.getBegin().orElseThrow()) <= 0) return "?" + name;
                }
            }
            if (p instanceof TypeDeclaration<?> && ids.containsKey(p)) {
                String scope = ids.get(p);
                if (scope.substring(scope.lastIndexOf('.') + 1).equals(name)) return scope;
                if (types.containsKey(qualify(scope, name))) return qualify(scope, name);
            }
        }
        String first = name.split("\\.")[0];
        String tail = name.substring(first.length());
        Set<String> imported = u.imports.get(first);
        if (imported != null) {
            if (imported.size() != 1) return "?" + name;
            String fqn = imported.iterator().next() + tail;
            return types.containsKey(fqn) ? fqn : "?" + fqn;
        }
        String local = qualify(u.pkg, name);
        if (types.containsKey(local)) return local;
        if (types.containsKey(name)) return name;
        Set<String> candidates = new HashSet<>();
        for (String star : u.stars) if (types.containsKey(qualify(star, name))) candidates.add(qualify(star, name));
        return candidates.size() == 1 ? candidates.iterator().next() : "?" + name;
    }
    void typeEdges(Type t, String src, Node at, Unit u) {
        // Scope nodes (Outer in Outer.Inner) are not separate uses of a type.
        if (t instanceof ClassOrInterfaceType c) {
            String resolved = resolve(c.getNameWithScope(), at, u);
            if (resolved != null) edge(src, "uses-type", resolved);
            for (ClassOrInterfaceType part = c; part != null; part = part.getScope().orElse(null))
                part.getTypeArguments().ifPresent(args -> args.forEach(a -> typeEdges(a, src, at, u)));
        } else for (Node child : t.getChildNodes()) if (child instanceof Type childType) typeEdges(childType, src, at, u);
    }
    void scan(Node n, String src, Unit u, boolean root) {
        if (!root && (n instanceof TypeDeclaration<?> || n instanceof CallableDeclaration<?> || n instanceof FieldDeclaration)) return;
        if (n instanceof ObjectCreationExpr call) edge(src, "calls-constructor", resolve(call.getType().getNameWithScope(), n, u));
        for (Node child : n.getChildNodes()) {
            if (n instanceof ObjectCreationExpr && child instanceof BodyDeclaration<?>) continue; // anonymous body has no named identity
            scan(child, src, u, false);
        }
    }
    void facts() {
        for (Unit u : units.values()) {
            for (ImportDeclaration i : u.tree.getImports()) edge(u.id, "imports", i.getNameAsString() + (i.isAsterisk() ? ".*" : ""));
        }
        for (Map.Entry<Node, String> entry : ids.entrySet()) {
            Node n = entry.getKey(); String id = entry.getValue(); Unit u = owners.get(n);
            if (n instanceof TypeDeclaration<?> t) {
                List<ClassOrInterfaceType> bases = new ArrayList<>();
                if (t instanceof ClassOrInterfaceDeclaration c) { bases.addAll(c.getExtendedTypes()); bases.addAll(c.getImplementedTypes()); }
                if (t instanceof EnumDeclaration e) bases.addAll(e.getImplementedTypes());
                if (t instanceof RecordDeclaration r) { bases.addAll(r.getImplementedTypes()); r.getParameters().forEach(p -> typeEdges(p.getType(), id, n, u)); }
                List<String> names = new ArrayList<>();
                for (ClassOrInterfaceType base : bases) {
                    String name = resolve(base.getNameWithScope(), n, u); names.add(name); edge(id, "extends", name);
                    base.getTypeArguments().ifPresent(args -> args.forEach(a -> typeEdges(a, id, n, u)));
                }
                elements.get(id).put("bases", names);
                if (t instanceof com.github.javaparser.ast.nodeTypes.NodeWithTypeParameters<?> p) p.getTypeParameters().forEach(x -> x.getTypeBound().forEach(b -> typeEdges(b, id, n, u)));
            } else if (n instanceof CallableDeclaration<?> c) {
                c.getParameters().forEach(p -> typeEdges(p.getType(), id, n, u));
                if (c instanceof MethodDeclaration m) typeEdges(m.getType(), id, n, u);
                c.getThrownExceptions().forEach(t -> typeEdges(t, id, n, u));
                c.getTypeParameters().forEach(p -> p.getTypeBound().forEach(t -> typeEdges(t, id, n, u)));
            } else if (n instanceof VariableDeclarator v) typeEdges(v.getType(), id, n, u);
            else if (n instanceof AnnotationMemberDeclaration a) typeEdges(a.getType(), id, n, u);
            scan(n, id, u, true);
        }
        Set<String> proposedFiles = units.values().stream().filter(u -> u.proposal).map(u -> u.file).collect(Collectors.toSet());
        edges.removeIf(e -> { String[] p = e.split("\t"); return p[1].equals("calls-constructor") && proposedFiles.contains(elements.get(p[0]).get("file")); });
    }
    @SuppressWarnings("unchecked")
    Object run(Map<String, Object> request) throws Exception {
        JavaParser parser = new JavaParser(new ParserConfiguration().setLanguageLevel(ParserConfiguration.LanguageLevel.JAVA_21));
        for (Object item : (List<Object>)request.get("files")) {
            Map<String, Object> f = (Map<String, Object>)item;
            Path path = Path.of((String)f.get("path"));
            ParseResult<CompilationUnit> parsed = parser.parse(path);
            if (!parsed.isSuccessful()) throw new IllegalArgumentException(path + ": " + parsed.getProblems());
            Unit u = new Unit(); u.tree = parsed.getResult().orElseThrow();
            u.pkg = u.tree.getPackageDeclaration().map(p -> p.getNameAsString()).orElse("");
            u.file = (String)f.get("file"); u.proposal = Boolean.TRUE.equals(f.get("proposal"));
            String filename = path.getFileName().toString().replaceFirst("\\.java$", "");
            u.id = qualify(u.pkg, filename);
            // A same-name top-level type always needs a distinct compilation-unit ID.
            if (u.tree.getTypes().stream().anyMatch(t -> t.getNameAsString().equals(filename))) u.id += ".java";
            if (!u.proposal && units.containsKey(u.id)) throw new IllegalArgumentException("duplicate module: " + u.id);
            Unit previous = units.get(u.id);
            if (u.proposal && previous == null) previous = units.get(u.id.endsWith(".java") ? u.id.substring(0, u.id.length() - 5) : u.id + ".java");
            if (u.proposal && previous != null) {
                u.file = previous.file;
                units.remove(previous.id);
                // Verification must include both identities if the collision suffix changes.
                proposalModules.add(previous.id);
            }
            if (u.proposal) proposalModules.add(u.id);
            units.put(u.id, u);
        }
        for (Object id : (List<Object>)request.getOrDefault("removed", List.of())) units.remove((String)id);
        if (request.containsKey("skeleton")) {
            Unit u = units.get(request.get("skeleton"));
            if (u == null) throw new IllegalArgumentException("module not found: " + request.get("skeleton"));
            CompilationUnit tree = u.tree.clone();
            tree.findAll(MethodDeclaration.class).forEach(m -> m.getBody().ifPresent(b -> m.setBody(throwBody())));
            tree.findAll(ConstructorDeclaration.class).forEach(c -> c.setBody(throwBody()));
            tree.findAll(CompactConstructorDeclaration.class).forEach(c -> c.setBody(throwBody()));
            tree.findAll(InitializerDeclaration.class).forEach(Node::remove);
            tree.findAll(FieldDeclaration.class).forEach(f -> f.getVariables().forEach(v -> v.removeInitializer()));
            tree.findAll(EnumConstantDeclaration.class).forEach(e -> { e.getArguments().clear(); e.getClassBody().clear(); });
            return Map.of("skeleton", text(tree) + "\n");
        }
        for (Unit u : units.values()) {
            element(u.id, "module", u.tree, u, "", false, null);
            for (ImportDeclaration i : u.tree.getImports()) {
                String name = i.getNameAsString();
                if (i.isAsterisk()) u.stars.add(name);
                else u.imports.computeIfAbsent(name.substring(name.lastIndexOf('.') + 1), k -> new HashSet<>()).add(name);
            }
            for (TypeDeclaration<?> t : u.tree.getTypes()) collect(t, u.pkg, u);
        }
        facts();
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("elements", new ArrayList<>(elements.values()));
        result.put("edges", edges.stream().map(e -> { String[] p = e.split("\t"); return Map.of("src", p[0], "kind", p[1], "dst", p[2]); }).toList());
        List<Object> proposed = proposalModules.stream().map(id -> (Object)Map.of("module", id, "kind", "calls-constructor")).toList();
        if (!proposed.isEmpty()) result.put("not_in_proposal", proposed);
        return result;
    }
    static BlockStmt throwBody() { return new BlockStmt().addStatement(new ThrowStmt(new NullLiteralExpr())); }
    static String json(Object value) {
        if (value == null) return "null";
        if (value instanceof String s) {
            StringBuilder b = new StringBuilder("\"");
            for (char c : s.toCharArray()) switch (c) {
                case '"' -> b.append("\\\""); case '\\' -> b.append("\\\\");
                case '\n' -> b.append("\\n"); case '\r' -> b.append("\\r"); case '\t' -> b.append("\\t");
                default -> { if (c < 32) b.append(String.format("\\u%04x", (int)c)); else b.append(c); }
            }
            return b.append('"').toString();
        }
        if (value instanceof Map<?, ?> m) return m.entrySet().stream().map(e -> json(e.getKey()) + ":" + json(e.getValue())).collect(Collectors.joining(",", "{", "}"));
        if (value instanceof Collection<?> c) return c.stream().map(Extract::json).collect(Collectors.joining(",", "[", "]"));
        return value.toString();
    }
    /** Request grammar is JSON objects, arrays, strings and booleans only. */
    static class Input {
        final String s; int at;
        Input(String s) { this.s = s; }
        void space() { while (at < s.length() && Character.isWhitespace(s.charAt(at))) at++; }
        Object read() {
            space(); char c = s.charAt(at++);
            if (c == '"') {
                StringBuilder b = new StringBuilder();
                while ((c = s.charAt(at++)) != '"') {
                    if (c == '\\') { c = s.charAt(at++); switch(c) {
                        case 'u' -> { c = (char)Integer.parseInt(s.substring(at, at + 4), 16); at += 4; }
                        case 'n' -> c = '\n'; case 'r' -> c = '\r'; case 't' -> c = '\t'; case 'b' -> c = '\b'; case 'f' -> c = '\f';
                    }} b.append(c);
                } return b.toString();
            }
            if (c == '{' || c == '[') {
                Map<String, Object> map = new LinkedHashMap<>(); List<Object> list = new ArrayList<>();
                space(); char end = c == '{' ? '}' : ']';
                if (s.charAt(at) == end) { at++; return c == '{' ? map : list; }
                do {
                    if (c == '{') { String key = (String)read(); space(); if (s.charAt(at++) != ':') throw new IllegalArgumentException("invalid JSON request"); map.put(key, read()); }
                    else list.add(read());
                    space(); char next = s.charAt(at++); if (next == end) break;
                    if (next != ',') throw new IllegalArgumentException("invalid JSON request");
                } while (true);
                return c == '{' ? map : list;
            }
            if (s.startsWith("true", at - 1)) { at += 3; return true; }
            if (s.startsWith("false", at - 1)) { at += 4; return false; }
            throw new IllegalArgumentException("invalid JSON request");
        }
    }
    @SuppressWarnings("unchecked") public static void main(String[] args) {
        try { System.out.println(json(new Extract().run((Map<String, Object>)new Input(new String(System.in.readAllBytes(), java.nio.charset.StandardCharsets.UTF_8)).read()))); }
        catch (Exception e) { System.err.println(e.getMessage()); System.exit(1); }
    }
}
