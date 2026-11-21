'use strict';

const fs = require('fs');
const path = require('path');
const ts = require('./vendor/typescript/typescript.js');
const printer = ts.createPrinter({ newLine: ts.NewLineKind.LineFeed, removeComments: true });
const moduleId = file => file.replace(/(?:\.d)?\.(?:[cm]?[jt]s|[jt]sx)$/, '').replaceAll('/', '.');
const text = node => node ? printer.printNode(ts.EmitHint.Unspecified, node, node.getSourceFile()).trim() : '';
const has = (node, kind) => !!node.modifiers?.some(m => m.kind === kind);
const nameOf = node => node.name && (ts.isIdentifier(node.name) || ts.isPrivateIdentifier(node.name)
    || ts.isStringLiteral(node.name) || ts.isNumericLiteral(node.name))
    ? node.name.text : null;

function run(req) {
    const modules = new Map();
    for (const file of req.files) {
        const id = moduleId(file.file);
        if (modules.has(id)) throw new Error(`duplicate module: ${id}`);
        modules.set(id, { ...file, content: fs.readFileSync(file.path, 'utf8') });
    }
    const proposed = [];
    if (req.proposal && fs.existsSync(req.proposal)) {
        const removed = path.join(req.proposal, 'REMOVED');
        if (fs.existsSync(removed)) {
            for (const id of fs.readFileSync(removed, 'utf8').split(/\r?\n/)) modules.delete(id.trim());
        }
        function overlay(dir) {
            for (const entry of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
                const file = path.join(dir, entry.name);
                if (entry.isDirectory()) overlay(file);
                else if (entry.name.endsWith('.d.ts')) {
                    const relative = path.relative(req.proposal, file).split(path.sep).join('/');
                    const id = moduleId(relative);
                    const original = modules.get(id);
                    const realFile = original?.file || relative.replace(/\.d\.ts$/, '.ts');
                    modules.set(id, { path: path.join(req.root, realFile), file: realFile,
                        content: fs.readFileSync(file, 'utf8') });
                    proposed.push(id);
                }
            }
        }
        overlay(req.proposal);
    }
    const sources = new Map();
    for (const [id, file] of modules) {
        const kind = /\.[cm]?jsx?$/.test(file.path) || !path.extname(file.path) ? ts.ScriptKind.JS
            : file.path.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
        const tree = ts.createSourceFile(file.path, file.content, ts.ScriptTarget.Latest, true, kind);
        if (tree.parseDiagnostics.length) {
            const d = tree.parseDiagnostics[0];
            throw new Error(`${file.file}:${tree.getLineAndCharacterOfPosition(d.start).line + 1}: ${ts.flattenDiagnosticMessageText(d.messageText, '\n')}`);
        }
        file.tree = tree;
        file.id = id;
        sources.set(path.resolve(file.path), tree);
    }
    const options = { allowJs: true, checkJs: true, noLib: true, noResolve: false,
        target: ts.ScriptTarget.Latest, module: ts.ModuleKind.CommonJS,
        moduleResolution: ts.ModuleResolutionKind.Node10 };
    // Resolution can see only extracted files, never installed packages or compiler libs.
    const host = {
        getSourceFile: file => sources.get(path.resolve(file)),
        fileExists: file => sources.has(path.resolve(file)),
        readFile: file => sources.get(path.resolve(file))?.text,
        directoryExists: dir => [...sources.keys()].some(file => file.startsWith(path.resolve(dir) + path.sep)),
        getDirectories: () => [], getCurrentDirectory: () => req.root,
        getCanonicalFileName: file => file, useCaseSensitiveFileNames: () => true,
        getNewLine: () => '\n', getDefaultLibFileName: () => '', writeFile: () => {},
    };
    const program = ts.createProgram([...sources.keys()], options, host);
    const checker = program.getTypeChecker();
    if (req.module) {
        const file = modules.get(req.module);
        if (!file) throw new Error(`module not found: ${req.module}`);
        return stub(file.tree);
    }
    const elements = new Map(), declarations = new Map(), nodeIds = new Map(), edges = new Map();
    function edge(src, kind, dst) {
        edges.set(JSON.stringify([src, kind, dst]), { src, kind, dst });
    }
    function parameters(node) {
        const generic = node.typeParameters?.length ? `<${node.typeParameters.map(text).join(', ')}>` : '';
        return generic + '(' + node.parameters.map(p => {
            const modifiers = p.modifiers?.filter(m => m.kind !== ts.SyntaxKind.Decorator).map(text).join(' ');
            return (modifiers ? modifiers + ' ' : '') + (p.dotDotDotToken ? '...' : '') + text(p.name)
                + (p.questionToken || p.initializer ? '?' : '') + (p.type ? ': ' + text(p.type) : '');
        }).join(', ') + ')' + (node.type ? ': ' + text(node.type) : '');
    }
    function add(node, id, kind, parent, file) {
        let signature = '';
        if (kind === 'method' || kind === 'function') signature = parameters(node);
        if (kind === 'attribute') signature = (node.questionToken ? '?' : '') + text(node.type);
        if (ts.isTypeAliasDeclaration(node)) signature = text(node.type);
        const decorators = ts.canHaveDecorators(node) ? (ts.getDecorators(node) || []).map(d => text(d.expression)) : [];
        if (ts.isInterfaceDeclaration(node)) decorators.unshift('interface');
        if (ts.isTypeAliasDeclaration(node)) decorators.unshift('type');
        // Modifiers are syntax facts too (except ambient/export/async, absent in stubs).
        for (const m of node.modifiers || []) {
            if ([ts.SyntaxKind.StaticKeyword, ts.SyntaxKind.ReadonlyKeyword, ts.SyntaxKind.PrivateKeyword,
                 ts.SyntaxKind.ProtectedKeyword, ts.SyntaxKind.PublicKeyword].includes(m.kind)) decorators.push(text(m));
        }
        const element = { id, kind, file: file.file, line: kind === 'module' ? 1
            : file.tree.getLineAndCharacterOfPosition(node.getStart(file.tree)).line + 1,
            signature, bases: [], decorators,
            abstract: ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node) || has(node, ts.SyntaxKind.AbstractKeyword) };
        const previous = elements.get(id);
        if (previous) {
            if (previous.kind !== kind) throw new Error(`conflicting element: ${id}`);
            // Overloads/accessors share one schema identity, retaining all signatures.
            if (signature !== previous.signature) previous.signature += ' | ' + signature;
        } else elements.set(id, element);
        declarations.set(node, id);
        nodeIds.set(node, id);
        if (node.name) declarations.set(node.name, id);
        if (parent) edge(parent, 'contains', id);
    }
    function collect(node, parent, file) {
        let id = parent;
        const name = nameOf(node);
        if ((ts.isClassDeclaration(node) || ts.isClassExpression(node) || ts.isInterfaceDeclaration(node)
             || ts.isTypeAliasDeclaration(node)) && name) {
            id = parent + '.' + name;
            add(node, id, 'class', parent, file);
        } else if (ts.isFunctionDeclaration(node) && name) {
            id = parent + '.' + name;
            add(node, id, 'function', parent, file);
        } else if (ts.isVariableDeclaration(node) && name && node.initializer && ts.isClassExpression(node.initializer)) {
            id = parent + '.' + name;
            add(node.initializer, id, 'class', parent, file);
            declarations.set(node, id);
            declarations.set(node.name, id);
            ts.forEachChild(node.initializer, child => collect(child, id, file));
            return;
        } else if (ts.isVariableDeclaration(node) && name && node.initializer
                   && (ts.isArrowFunction(node.initializer) || ts.isFunctionExpression(node.initializer))) {
            id = parent + '.' + name;
            add(node.initializer, id, 'function', parent, file);
            declarations.set(node, id);
            declarations.set(node.name, id);
        } else if (ts.isConstructorDeclaration(node) || ((ts.isMethodDeclaration(node) || ts.isMethodSignature(node)
                   || ts.isGetAccessorDeclaration(node) || ts.isSetAccessorDeclaration(node)) && name)) {
            id = parent + '.' + (ts.isConstructorDeclaration(node) ? 'constructor' : name);
            add(node, id, 'method', parent, file);
        } else if ((ts.isPropertyDeclaration(node) || ts.isPropertySignature(node)) && name) {
            id = parent + '.' + name;
            add(node, id, 'attribute', parent, file);
        } else if (ts.isParameter(node) && name && ts.isConstructorDeclaration(node.parent)
                   && ts.isParameterPropertyDeclaration(node, node.parent)) {
            const cls = nodeIds.get(node.parent.parent);
            if (cls) {
                add(node, cls + '.' + name, 'attribute', cls, file);
                nodeIds.delete(node); // It remains a parameter in its constructor's scope too.
            }
        }
        // An anonymous default class has no exact class id in this schema.
        if ((ts.isClassDeclaration(node) || ts.isClassExpression(node)) && !nodeIds.has(node)) return;
        ts.forEachChild(node, child => collect(child, id, file));
    }
    for (const file of modules.values()) {
        add(file.tree, file.id, 'module', null, file);
        ts.forEachChild(file.tree, node => collect(node, file.id, file));
    }
    const written = new Set();
    function writes(node) {
        if (ts.isBinaryExpression(node) && node.operatorToken.kind >= ts.SyntaxKind.FirstAssignment
            && node.operatorToken.kind <= ts.SyntaxKind.LastAssignment) {
            const symbol = checker.getSymbolAtLocation(node.left);
            // CommonJS export assignment is itself the export declaration.
            if (symbol && !symbol.declarations?.includes(node.left)) written.add(symbol);
        }
        if ((ts.isPrefixUnaryExpression(node) || ts.isPostfixUnaryExpression(node))
            && [ts.SyntaxKind.PlusPlusToken, ts.SyntaxKind.MinusMinusToken].includes(node.operator)) {
            const symbol = checker.getSymbolAtLocation(node.operand);
            if (symbol) written.add(symbol);
        }
        ts.forEachChild(node, writes);
    }
    for (const file of modules.values()) writes(file.tree);
    function symbolId(symbol, seen = new Set()) {
        if (!symbol || seen.has(symbol) || written.has(symbol)) return null;
        seen.add(symbol);
        if (symbol.flags & ts.SymbolFlags.Alias) return symbolId(checker.getAliasedSymbol(symbol), seen);
        if (symbol.declarations?.length === 1) {
            const declaration = symbol.declarations[0];
            if (ts.isBinaryExpression(declaration) && ts.isIdentifier(declaration.right))
                return symbolId(checker.getSymbolAtLocation(declaration.right), seen);
            if (ts.isShorthandPropertyAssignment(declaration))
                return symbolId(checker.getShorthandAssignmentValueSymbol(declaration), seen);
            if (ts.isPropertyAssignment(declaration) && ts.isIdentifier(declaration.initializer))
                return symbolId(checker.getSymbolAtLocation(declaration.initializer), seen);
        }
        const ids = new Set((symbol.declarations || []).map(d => declarations.get(d)).filter(Boolean));
        // A runtime reassignment or merged conflicting binding is not a static identity.
        if ((symbol.declarations || []).some(d => !declarations.has(d))) return null;
        return ids.size === 1 ? [...ids][0] : null;
    }
    function resolve(node) {
        return symbolId(checker.getSymbolAtLocation(node));
    }
    function moduleTarget(specifier, file) {
        const resolved = ts.resolveModuleName(specifier, file.path, options, host).resolvedModule;
        return resolved ? sources.get(path.resolve(resolved.resolvedFileName)) : null;
    }
    function exported(tree, name) {
        const symbol = checker.getSymbolAtLocation(tree) || tree.symbol;
        return symbol && symbolId(checker.getExportsOfModule(symbol).find(s => s.name === name));
    }
    const requires = new Map();
    function requireBinding(node, tree, binding) {
        if (ts.isIdentifier(binding)) requires.set(checker.getSymbolAtLocation(binding), { tree });
        else if (ts.isObjectBindingPattern(binding)) {
            for (const item of binding.elements) {
                if (ts.isIdentifier(item.name) && !item.dotDotDotToken) requires.set(checker.getSymbolAtLocation(item.name),
                    { tree, name: text(item.propertyName || item.name) });
            }
        }
    }
    for (const file of modules.values()) {
        function imports(node, owner) {
            owner = nodeIds.get(node) || owner;
            if (ts.isImportTypeNode(node) && ts.isLiteralTypeNode(node.argument)
                && ts.isStringLiteralLike(node.argument.literal)) {
                const specifier = node.argument.literal.text;
                const tree = moduleTarget(specifier, file);
                edge(owner, 'imports', tree ? moduleId(path.relative(req.root, tree.fileName).split(path.sep).join('/')) : '?' + specifier);
                const dst = node.qualifier ? reference(node.qualifier) : tree && declarations.get(tree);
                edge(owner, 'uses-type', dst || '?' + text(node));
            }
            if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier
                && ts.isStringLiteralLike(node.moduleSpecifier)) {
                const specifier = node.moduleSpecifier.text;
                const tree = moduleTarget(specifier, file);
                const clause = node.importClause;
                const bindings = [];
                if (clause?.name) bindings.push(['default', clause.name]);
                const named = clause?.namedBindings || node.exportClause;
                if (named && (ts.isNamedImports(named) || ts.isNamedExports(named))) {
                    for (const item of named.elements) bindings.push([text(item.propertyName || item.name), item.name]);
                }
                if (bindings.length) {
                    for (const [name] of bindings) edge(owner, 'imports', (tree && exported(tree, name)) || `?${specifier}.${name}`);
                } else edge(owner, 'imports', tree ? modules.get(moduleId(path.relative(req.root, tree.fileName).split(path.sep).join('/'))).id : '?' + specifier);
            }
            if (ts.isImportEqualsDeclaration(node) && ts.isExternalModuleReference(node.moduleReference)
                && node.moduleReference.expression && ts.isStringLiteralLike(node.moduleReference.expression)) {
                const specifier = node.moduleReference.expression.text;
                const tree = moduleTarget(specifier, file);
                edge(owner, 'imports', tree ? moduleId(path.relative(req.root, tree.fileName).split(path.sep).join('/')) : '?' + specifier);
                requireBinding(node, tree, node.name);
            }
            const literalImport = ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword;
            const literalRequire = ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === 'require'
                && !checker.getSymbolAtLocation(node.expression)?.declarations?.length;
            if ((literalImport || literalRequire) && node.arguments.length === 1
                && ts.isStringLiteralLike(node.arguments[0])) {
                const specifier = node.arguments[0].text;
                const tree = moduleTarget(specifier, file);
                const binding = literalRequire && ts.isVariableDeclaration(node.parent) ? node.parent.name : null;
                if (binding) requireBinding(node, tree, binding);
                if (binding && ts.isObjectBindingPattern(binding)) {
                    for (const item of binding.elements) {
                        const name = text(item.propertyName || item.name);
                        edge(owner, 'imports', (tree && exported(tree, name)) || `?${specifier}.${name}`);
                    }
                } else edge(owner, 'imports', tree ? moduleId(path.relative(req.root, tree.fileName).split(path.sep).join('/')) : '?' + specifier);
            }
            ts.forEachChild(node, child => imports(child, owner));
        }
        imports(file.tree, file.id);
    }
    function reference(node) {
        const direct = resolve(node);
        if (direct) return direct;
        const symbol = checker.getSymbolAtLocation(ts.isPropertyAccessExpression(node) ? node.expression : node);
        const binding = !written.has(symbol) && requires.get(symbol);
        if (binding?.tree) return exported(binding.tree, binding.name || (ts.isPropertyAccessExpression(node) ? node.name.text : 'export='));
        return null;
    }
    function scan(node, owner) {
        if ((ts.isClassDeclaration(node) || ts.isClassExpression(node)) && !nodeIds.has(node)) return;
        owner = nodeIds.get(node) || owner;
        if (node.heritageClauses) {
            const bases = [];
            for (const clause of node.heritageClauses) for (const type of clause.types) {
                const dst = reference(type.expression) || '?' + text(type.expression);
                bases.push(dst);
                edge(owner, 'extends', dst);
            }
            elements.get(owner).bases = bases;
        }
        if (ts.isTypeReferenceNode(node) || ts.isTypeQueryNode(node)) {
            const ref = ts.isTypeReferenceNode(node) ? node.typeName : node.exprName;
            const symbol = checker.getSymbolAtLocation(ref);
            // Generic parameters are declarations, not unresolved external types.
            if (!symbol?.declarations?.some(ts.isTypeParameterDeclaration)) edge(owner, 'uses-type', reference(ref) || '?' + text(ref));
        }
        if (ts.isParameter(node) && declarations.has(node) && node.type) scan(node.type, declarations.get(node));
        if (ts.isNewExpression(node)) edge(owner, 'calls-constructor', reference(node.expression) || '?' + text(node.expression));
        ts.forEachChild(node, child => scan(child, owner));
    }
    for (const file of modules.values()) scan(file.tree, file.id);
    for (const element of elements.values()) {
        const constructor = elements.get(element.id + '.constructor');
        if (element.kind === 'class' && constructor) element.signature = constructor.signature;
    }
    const facts = { source: 'extracted', source_path: req.src, package_root: req.root, excludes: req.excludes,
        elements: [...elements.values()].sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
        edges: [...edges.values()].filter(e => !(e.kind === 'calls-constructor'
            && proposed.some(m => elements.get(e.src).file === modules.get(m).file)))
            .sort((a, b) => {
                for (const field of ['src', 'kind', 'dst']) if (a[field] !== b[field]) return a[field] < b[field] ? -1 : 1;
                return 0;
            }) };
    if (proposed.length) facts.not_in_proposal = proposed.sort().map(module => ({ module, kind: 'calls-constructor' }));
    return facts;
}

function stub(tree) {
    const f = ts.factory;
    const exports = tree.symbol?.exports || new Map();
    function exportStatement(name, value) {
        return f.createExportDeclaration(undefined, false, f.createNamedExports([
            f.createExportSpecifier(false, name === value.text ? undefined : value, f.createIdentifier(name))
        ]), undefined);
    }
    function visit(node) {
        if (ts.isClassStaticBlockDeclaration(node)) return undefined;
        if (ts.isParameter(node)) return f.updateParameterDeclaration(node, node.modifiers, node.dotDotDotToken,
            node.name, node.questionToken || (node.initializer ? f.createToken(ts.SyntaxKind.QuestionToken) : undefined), node.type, undefined);
        if (ts.isFunctionDeclaration(node)) return f.updateFunctionDeclaration(node,
            node.modifiers?.filter(m => m.kind !== ts.SyntaxKind.AsyncKeyword), node.asteriskToken, node.name,
            node.typeParameters, node.parameters.map(visit), node.type, undefined);
        if (ts.isMethodDeclaration(node)) return f.updateMethodDeclaration(node,
            node.modifiers?.filter(m => m.kind !== ts.SyntaxKind.AsyncKeyword), node.asteriskToken, node.name,
            node.questionToken, node.typeParameters, node.parameters.map(visit), node.type, undefined);
        if (ts.isConstructorDeclaration(node)) return f.updateConstructorDeclaration(node, node.modifiers, node.parameters.map(visit), undefined);
        if (ts.isGetAccessorDeclaration(node)) return f.updateGetAccessorDeclaration(node, node.modifiers, node.name, node.parameters.map(visit), node.type, undefined);
        if (ts.isSetAccessorDeclaration(node)) return f.updateSetAccessorDeclaration(node, node.modifiers, node.name, node.parameters.map(visit), undefined);
        if (ts.isPropertyDeclaration(node)) return f.updatePropertyDeclaration(node, node.modifiers, node.name,
            node.questionToken || node.exclamationToken, node.type, undefined);
        if (ts.isVariableStatement(node)) {
            const result = [];
            for (const decl of node.declarationList.declarations) {
                if (ts.isIdentifier(decl.name) && decl.initializer && ts.isClassExpression(decl.initializer)) {
                    const cls = decl.initializer;
                    // Preserve a named expression's lexical name; anonymous expressions use their binding.
                    if (cls.name && cls.name.text !== decl.name.text) {
                        result.push(f.updateVariableStatement(node, node.modifiers,
                            f.updateVariableDeclarationList(node.declarationList, [f.updateVariableDeclaration(decl,
                                decl.name, decl.exclamationToken, decl.type, ts.visitEachChild(cls, visit, nullTransformationContext))])));
                    } else result.push(f.createClassDeclaration(node.modifiers, decl.name, cls.typeParameters,
                        cls.heritageClauses, cls.members.map(visit).filter(Boolean)));
                } else if (ts.isIdentifier(decl.name) && decl.initializer && (ts.isArrowFunction(decl.initializer) || ts.isFunctionExpression(decl.initializer))) {
                    const fn = decl.initializer;
                    result.push(f.createFunctionDeclaration(node.modifiers, undefined, decl.name, fn.typeParameters,
                        fn.parameters.map(visit), fn.type, undefined));
                } else if (decl.initializer && ts.isCallExpression(decl.initializer) && ts.isIdentifier(decl.initializer.expression)
                    && decl.initializer.expression.text === 'require') result.push(node);
                else result.push(f.updateVariableStatement(node, node.modifiers,
                    f.updateVariableDeclarationList(node.declarationList, [f.updateVariableDeclaration(decl, decl.name,
                        decl.exclamationToken, decl.type, undefined)])));
            }
            return result;
        }
        if (ts.isExpressionStatement(node)) {
            const expression = node.expression;
            if (ts.isBinaryExpression(expression) && expression.operatorToken.kind === ts.SyntaxKind.EqualsToken) {
                for (const [name, symbol] of exports) {
                    if (symbol.declarations?.includes(expression.left) && ts.isIdentifier(expression.right))
                        return exportStatement(name, expression.right);
                    if (name === 'export=' && symbol.declarations?.includes(expression) && ts.isIdentifier(expression.right))
                        return f.createExportAssignment(undefined, true, expression.right);
                }
                if (ts.isObjectLiteralExpression(expression.right)) {
                    const statements = [];
                    for (const property of expression.right.properties) {
                        const name = nameOf(property);
                        if (name && exports.get(name)?.declarations?.includes(property)) {
                            const value = ts.isShorthandPropertyAssignment(property) ? property.name : property.initializer;
                            if (value && ts.isIdentifier(value)) statements.push(exportStatement(name, value));
                        }
                    }
                    return statements;
                }
            }
            return undefined;
        }
        return ts.visitEachChild(node, visit, nullTransformationContext);
    }
    const nullTransformationContext = { ...ts.nullTransformationContext, factory: f };
    return printer.printFile(ts.visitNode(tree, visit));
}

try {
    process.stdout.write(JSON.stringify(run(JSON.parse(fs.readFileSync(0, 'utf8')))) + '\n');
} catch (error) {
    process.stderr.write(error.message + '\n');
    process.exitCode = 1;
}
