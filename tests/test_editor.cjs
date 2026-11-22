"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const http = require("node:http");
const Module = require("node:module");
const os = require("node:os");
const path = require("node:path");

async function exercise() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "kirat-editor-fixture-"));
  const fixture = http.createServer((req, res) => {
    req.resume();
    req.once("end", () => {
      res.setHeader("Content-Type", "application/json");
      res.end(JSON.stringify({message: {content: "result = 42\n"}}));
    });
  });
  await new Promise(resolve => fixture.listen(0, "127.0.0.1", resolve));
  const file = path.join(root, "calc.py");
  fs.writeFileSync(file, "result = 0\n");
  fs.writeFileSync(path.join(root, "check.py"),
    "from calc import result\nassert result == 42\nprint('check passed')\n");
  const python = process.env.KIRAT_TEST_PYTHON || (process.platform === "win32" ? "python" : "python3");
  fs.writeFileSync(path.join(root, "kirat.json"), JSON.stringify({
    commands: {verify: [python, "check.py"]}
  }));

  const uri = (scheme, value) => ({scheme, fsPath: value, toString: () => scheme + ":" + value});
  const folder = {uri: uri("file", root)};
  const originalDocument = {uri: uri("file", file), isDirty: false};
  const commands = new Map();
  const approved = [];
  const inputs = ["Fix result", "check.py"];
  const errors = [];
  let output = "";
  let provider;
  const fake = {
    Uri: {parse: (value) => uri("kirat-review", value)},
    commands: {registerCommand(name, handler) { commands.set(name, handler); }},
    workspace: {
      isTrusted: true, textDocuments: [originalDocument],
      getWorkspaceFolder: value => value.scheme === "file" ? folder : undefined,
      getConfiguration: () => ({get: name => name === "python" ? python : fixture.address().port}),
      registerTextDocumentContentProvider(_, value) { provider = value; },
      openTextDocument: async (value) => ({uri: value, text: provider.provideTextDocumentContent(value)}),
    },
    window: {
      activeTextEditor: {document: originalDocument},
      createOutputChannel: () => ({append: value => { output += value; }, show() {}}),
      showInputBox: async () => inputs.shift(),
      showQuickPick: async checks => checks[0],
      showWarningMessage: async (...args) => approved.shift() ? args.at(-1) : undefined,
      showErrorMessage: async value => { errors.push(value); },
      showInformationMessage: async () => {},
      showTextDocument: async doc => { fake.window.activeTextEditor = {document: doc}; },
    }
  };

  const originalLoad = Module._load;
  try {
    Module._load = function(name, ...args) {
      return name === "vscode" ? fake : originalLoad.call(this, name, ...args);
    };
    require("../editor/extension").activate({
      subscriptions: [], asAbsolutePath: name => path.resolve(__dirname, "..", name)
    });
    Module._load = originalLoad;
    approved.push(true);
    await commands.get("kirat.previewRepair")();
    assert.deepEqual(errors, []);
    assert.match(fake.window.activeTextEditor.document.text, /\+result = 42/);
    assert.match(output, /Candidate 1 verify: exit 0/);
    assert.match(output, /check passed/);
    assert.equal(fs.readFileSync(file, "utf8"), "result = 0\n");
    approved.push(false);
    await commands.get("kirat.applyRepair")();
    assert.equal(fs.readFileSync(file, "utf8"), "result = 0\n");
    originalDocument.isDirty = true;
    await commands.get("kirat.applyRepair")();
    assert.match(errors.pop(), /Save your project files/);
    originalDocument.isDirty = false;
    approved.push(true);
    await commands.get("kirat.applyRepair")();
    assert.deepEqual(errors, []);
    assert.match(output, /Recheck verify: exit 0/);
    assert.match(output, /Checkpoint [a-f0-9]{32}/);
    assert.equal(fs.readFileSync(file, "utf8"), "result = 42\n");
    console.log("PASS editor command harness with real Kirat subprocess: tested preview, cancellation, dirty-file guard, approval, recheck and checkpoint.");
  } finally {
    Module._load = originalLoad;
    fixture.close();
    fs.rmSync(root, {recursive: true, force: true});
  }
}
exercise().catch(error => { console.error(error); process.exitCode = 1; });
