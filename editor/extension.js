"use strict";
const vscode = require("vscode");
const path = require("node:path");
const {execFile} = require("node:child_process");

function activate(context) {
  const log = vscode.window.createOutputChannel("Kirat Tests");
  let review;
  let running = false;
  const previews = new Map();
  const provider = vscode.workspace.registerTextDocumentContentProvider("kirat-review", {
    provideTextDocumentContent: (uri) => previews.get(uri.toString()) || ""
  });
  function command(root, args) {
    const python = vscode.workspace.getConfiguration("kirat").get("python") ||
      (process.platform === "win32" ? "python" : "python3");
    return new Promise((resolve, reject) => {
      const process = execFile(python, [context.asAbsolutePath("kirat.py"), "--root", root, ...args],
        {cwd: root, windowsHide: true, maxBuffer: 1024 * 1024, timeout: 300000,
         env: {...global.process.env, PYTHONIOENCODING: "utf-8"}},
        (error, stdout) => error ? reject(new Error("Kirat exited unsuccessfully. See Kirat Tests.")) : resolve(stdout));
      process.stdout.on("data", (data) => log.append(data));
      process.stderr.on("data", (data) => log.append(data));
    });
  }
  function checkWorkspace(folder) {
    if (!vscode.workspace.isTrusted || !folder || folder.uri.scheme !== "file") {
      throw new Error("Open a trusted local project first.");
    }
    if (vscode.workspace.textDocuments.some(doc => doc.isDirty && doc.uri.scheme === "file" &&
        vscode.workspace.getWorkspaceFolder(doc.uri)?.uri.toString() === folder.uri.toString())) {
      throw new Error("Save your project files before continuing.");
    }
  }
  function guarded(handler) {
    return async () => {
      if (running) return vscode.window.showWarningMessage("Kirat is already running.");
      running = true;
      try { await handler(); }
      catch (error) { await vscode.window.showErrorMessage(error.message); }
      finally { running = false; }
    };
  }
  const preview = vscode.commands.registerCommand("kirat.previewRepair", guarded(async () => {
    review = undefined;
    const file = vscode.window.activeTextEditor?.document.uri;
    const folder = file && vscode.workspace.getWorkspaceFolder(file);
    checkWorkspace(folder);
    if (file.scheme !== "file") throw new Error("Select a local source file.");
    const root = folder.uri.fsPath;
    const target = path.relative(root, file.fsPath);
    const task = await vscode.window.showInputBox({prompt: "Describe the change to the active source file"});
    if (!task?.trim()) return;
    const extra = await vscode.window.showInputBox({prompt: "Read-only test and dependency paths, comma-separated"});
    if (extra === undefined) return;
    const inventory = JSON.parse(await command(root, ["inspect"]));
    const check = await vscode.window.showQuickPick(inventory.commands, {placeHolder: "Choose a check from kirat.json"});
    if (!check) return;
    const answer = await vscode.window.showWarningMessage(
      "Run the configured check and its before-run hook in a temporary copy using your OS permissions?",
      {modal: true}, "Run staged checks");
    if (answer !== "Run staged checks") return;
    checkWorkspace(folder);
    const inputs = extra.split(",").map(item => item.trim()).filter(Boolean).flatMap(item => ["--read", item]);
    log.show(true);
    const port = vscode.workspace.getConfiguration("kirat").get("ollamaPort") || 11434;
    const result = await command(root, ["repair", "--write", target, "--test", check, "--port", String(port), ...inputs,
      "--proposal", "--approve", "--", task]);
    const id = result.trimEnd().match(/\nProposal ID: ([a-f0-9]{64})$/)?.[1];
    if (!id) throw new Error("Kirat did not produce a reviewed proposal.");
    const uri = vscode.Uri.parse("kirat-review:/" + id + ".diff");
    previews.clear();
    previews.set(uri.toString(), result);
    const doc = await vscode.workspace.openTextDocument(uri);
    await vscode.window.showTextDocument(doc, {preview: false});
    review = {folder, id, uri};
  }));
  const apply = vscode.commands.registerCommand("kirat.applyRepair", guarded(async () => {
    if (!review || vscode.window.activeTextEditor?.document.uri.toString() !== review.uri.toString()) {
      throw new Error("Open the Kirat preview you want to approve first.");
    }
    checkWorkspace(review.folder);
    const answer = await vscode.window.showWarningMessage(
      "Re-run the configured check, then apply this exact reviewed proposal and create a checkpoint?",
      {modal: true}, "Apply reviewed repair");
    if (answer !== "Apply reviewed repair") return;
    checkWorkspace(review.folder);
    log.show(true);
    await command(review.folder.uri.fsPath, ["apply-proposal", review.id, "--approve"]);
    review = undefined;
    await vscode.window.showInformationMessage("Kirat applied the reviewed repair. See Kirat Tests for the result.");
  }));
  context.subscriptions.push(log, provider, preview, apply);
}

module.exports = {activate};
