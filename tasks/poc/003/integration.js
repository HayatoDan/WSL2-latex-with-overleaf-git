// VS Code's extension test runner, using the copied LaTeX Workshop extension.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { performance } = require('node:perf_hooks')
const { setTimeout: sleep } = require('node:timers/promises')
const vscode = require('vscode')

async function until(predicate, name, timeout = 20000) {
    const end = performance.now() + timeout
    while (performance.now() < end) {
        if (await predicate()) return
        await sleep(30)
    }
    throw new Error('Timeout: ' + name)
}

exports.run = async function () {
    const result = {}
    const report = path.join(__dirname, 'integration-result.json')
    const dir = vscode.workspace.workspaceFolders?.[0]?.uri
    const file = (...parts) => vscode.Uri.joinPath(dir, ...parts)
    const root = file('doc', 'main.tex')
    const pdf = file('doc', 'build', 'main.pdf')
    const child = file('doc', 'parts', 'detail.tex')
    const state = require(path.join(__dirname, 'integration-config.json'))
    try {
        result.local = process.platform === 'win32' && !vscode.env.remoteName && dir.scheme === 'file'
        assert(result.local)
        result.editorVersion = vscode.version
        const ext = vscode.extensions.getExtension('James-Yu.latex-workshop')
        assert(ext)
        await ext.activate()
        result.extensionVersion = ext.packageJSON.version
        const { lw } = require(path.join(ext.extensionPath, 'out/src/lw.js'))
        const { synctex } = require(path.join(ext.extensionPath, 'out/src/locate/synctex.js'))
        const worker = require(path.join(ext.extensionPath, 'out/src/locate/synctex/worker.js'))
        const manager = require(path.join(ext.extensionPath, 'out/src/preview/viewer/pdfviewermanager.js'))
        let built = 0
        let loaded = 0
        lw.event.on(lw.event.BuildDone, () => built = performance.now())
        lw.event.on(lw.event.ViewerPageLoaded, () => loaded = performance.now())
        const editor = await vscode.window.showTextDocument(root)
        await vscode.commands.executeCommand('latex-workshop.build')
        await until(() => built && fs.existsSync(pdf.fsPath), 'manual build', 60000)
        result.manualBuild = true
        await vscode.commands.executeCommand('latex-workshop.view')
        await until(() => loaded, 'PDF page loaded')
        result.pdfTab = Boolean(manager.getClients(pdf)?.size)
        assert(result.pdfTab)
        const childEditor = await vscode.window.showTextDocument(child)
        const saved = performance.now()
        const previous = fs.statSync(pdf.fsPath).mtimeMs
        built = loaded = 0
        await childEditor.edit(builder => builder.insert(new vscode.Position(1, 0), 'Updated on save. '))
        assert(await childEditor.document.save())
        await until(() => built && loaded && fs.statSync(pdf.fsPath).mtimeMs > previous, 'save and PDF refresh')
        result.saveToBuildDoneMs = Math.round(built - saved)
        result.buildDoneToPageLoadedMs = Math.round(loaded - built)
        result.saveToPageLoadedMs = Math.round(loaded - saved)

        // Exercise the actual extension parser with both same-named inputs and a Unicode path.
        result.sync = {}
        for (const parts of [['detail.tex'], ['other', 'detail.tex'], ['日本語 (sample).tex']]) {
            const target = file('doc', 'parts', ...parts)
            const record = await worker.syncTeXToPDF(2, target.fsPath, pdf)
            const back = record && await worker.syncTeXToTeX(record.page, record.x + 2, record.y - 1, pdf)
            const forward = Boolean(record)
            const reverse = back?.input === target.fsPath && back.line === 2
            result.sync[parts.join('/')] = { forward, reverse }
            if (reverse) {
                await synctex.toTeX({ page: record.page, pos: [record.x + 2, record.y - 1],
                    textBeforeSelection: '', textAfterSelection: '' }, pdf)
                result.reverseEditor = vscode.window.activeTextEditor?.document.uri.fsPath === target.fsPath
            }
        }

        const unchanged = fs.readFileSync(pdf.fsPath)
        await vscode.window.showTextDocument(childEditor.document)
        await childEditor.edit(builder => builder.insert(new vscode.Position(1, 0), '\\UndefinedTask003 '))
        await childEditor.document.save()
        await until(() => vscode.languages.getDiagnostics(child).some(d =>
            d.severity === vscode.DiagnosticSeverity.Error && d.range.start.line === 1), 'child error diagnostic')
        result.childError = true
        result.stalePdfReadable = unchanged.equals(fs.readFileSync(pdf.fsPath))
        await childEditor.edit(builder => builder.delete(new vscode.Range(1, 0, 1, '\\UndefinedTask003 '.length)))
        await childEditor.document.save()
        await until(() => !vscode.languages.getDiagnostics(child).some(d => d.severity === vscode.DiagnosticSeverity.Error),
            'error clears after correction')
        result.recovered = true
    } catch (error) {
        result.failure = String(error.message).replaceAll(dir?.fsPath ?? '<none>', '<fixture>')
    } finally {
        fs.writeFileSync(report.replace('.json', '-' + state.side + '.json'), JSON.stringify(result))
    }
    assert(!result.failure, result.failure)
}
