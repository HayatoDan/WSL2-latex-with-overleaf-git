// VS Code's extension test runner, using the copied LaTeX Workshop extension.
const assert = require('node:assert/strict')
const { execFile } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')
const { createRequire } = require('node:module')
const { performance } = require('node:perf_hooks')
const { setTimeout: sleep } = require('node:timers/promises')
const { promisify } = require('node:util')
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
        // Use the loaded entry point's path spelling so Windows casing does not
        // create a second copy of the extension's internal module state.
        const entry = path.resolve(ext.extensionPath, ext.packageJSON.main)
        const loadedEntry = Object.keys(require.cache).find(name => name.toLowerCase() === entry.toLowerCase())
        assert(loadedEntry, 'Active LaTeX Workshop entry point missing from the module cache')
        const fromExtension = createRequire(loadedEntry)
        const { lw } = fromExtension('./lw.js')
        const { synctex } = fromExtension('./locate/synctex.js')
        const worker = fromExtension('./locate/synctex/worker.js')
        const manager = fromExtension('./preview/viewer/pdfviewermanager.js')
        let built = 0
        let loaded = 0
        let initiated = 0
        lw.event.on(lw.event.BuildDone, () => built = performance.now())
        lw.event.on(lw.event.ViewerPageLoaded, () => loaded = performance.now())
        lw.event.on(lw.event.AutoBuildInitiated, () => initiated = performance.now())
        await vscode.window.showTextDocument(root)
        await vscode.commands.executeCommand('latex-workshop.build')
        await until(() => built && fs.existsSync(pdf.fsPath), 'manual build', 60000)
        result.manualBuild = true
        await vscode.commands.executeCommand('latex-workshop.view')
        await until(() => loaded, 'PDF page loaded')
        result.pdfTab = Boolean(manager.getClients(pdf)?.size)
        assert(result.pdfTab)
        const childEditor = await vscode.window.showTextDocument(child)
        const previous = fs.statSync(pdf.fsPath).mtimeMs
        built = loaded = 0
        await childEditor.edit(builder => builder.insert(new vscode.Position(1, 0), 'Updated on save. '))
        const saved = performance.now()
        assert(await childEditor.document.save())
        await until(() => built && loaded && fs.statSync(pdf.fsPath).mtimeMs > previous, 'save and PDF refresh')
        if (initiated >= saved && initiated <= built) {
            result.saveToAutoBuildInitiatedMs = Math.round(initiated - saved)
            result.autoBuildInitiatedToDoneMs = Math.round(built - initiated)
        }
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
            const reverse = back?.line === 2 && lw.file.toUri(back.input).fsPath === target.fsPath
            result.sync[parts.join('/')] = { forward, reverse }
            if (reverse) {
                await synctex.toTeX({ page: record.page, pos: [record.x + 2, record.y - 1],
                    textBeforeSelection: '', textAfterSelection: '' }, pdf)
                const active = vscode.window.activeTextEditor
                result.sync[parts.join('/')].reverseEditor =
                    active?.document.uri.fsPath === target.fsPath && active.selection.active.line === 1
            }
        }

        const unchanged = fs.readFileSync(pdf.fsPath)
        const syncFile = file('doc', 'build', 'main.synctex.gz').fsPath
        const invalidCommand = '\\UndefinedTask003 '
        const errorEditor = await vscode.window.showTextDocument(childEditor.document)
        assert(await errorEditor.edit(builder => builder.insert(new vscode.Position(1, 0), invalidCommand)))
        try {
            assert(await errorEditor.document.save())
            await until(() => vscode.languages.getDiagnostics(child).some(d =>
                d.severity === vscode.DiagnosticSeverity.Error && d.range.start.line === 1), 'child error diagnostic')
            result.childError = true
            result.previousPdfUnchanged = fs.existsSync(pdf.fsPath) && unchanged.equals(fs.readFileSync(pdf.fsPath))
            result.failedBuildSyncRemoved = !fs.existsSync(syncFile)
        } finally {
            built = 0
            assert(await errorEditor.edit(builder => builder.delete(new vscode.Range(1, 0, 1, invalidCommand.length))))
            assert(await errorEditor.document.save())
        }
        await until(() => built && fs.existsSync(syncFile) &&
            !vscode.languages.getDiagnostics(child).some(d => d.severity === vscode.DiagnosticSeverity.Error),
            'successful rebuild and cleared diagnostic')
        result.recovered = true
        assert(result.failedBuildSyncRemoved, 'Failed build kept SyncTeX data')
        assert(Object.values(result.sync).every(s => s.forward && s.reverse && s.reverseEditor),
            'SyncTeX did not reach the expected files and lines')

        const marker = 'Final save ' + Date.now()
        const lastPdf = fs.statSync(pdf.fsPath).mtimeMs
        const beforeBurst = built
        assert(await errorEditor.edit(builder => builder.insert(new vscode.Position(1, 0), 'Interim save. ')))
        assert(await errorEditor.document.save())
        assert(await errorEditor.edit(builder => builder.replace(new vscode.Range(1, 0, 1, 'Interim save. '.length),
            marker + '. ')))
        assert(await errorEditor.document.save())
        const recipe = vscode.workspace.getConfiguration('latex-workshop', root).get('latex.tools')[0]
        let inspected = beforeBurst
        await until(async () => {
            if (built <= inspected || fs.statSync(pdf.fsPath).mtimeMs <= lastPdf) return false
            inspected = built
            try {
                const { stdout } = await promisify(execFile)(recipe.command,
                    [...recipe.args.slice(0, -2), dir.fsPath, root.fsPath, '--pdf-text'], { timeout: 15000 })
                return stdout.includes(marker)
            } catch (error) {
                if (error.code === 75) return false
                throw error
            }
        }, 'PDF contains the final save')
        result.rapidSavesLastPdf = true
    } catch (error) {
        result.failure = String(error.message).replaceAll(dir?.fsPath ?? '<none>', '<fixture>')
    } finally {
        fs.writeFileSync(report.replace('.json', '-' + state.side + '.json'), JSON.stringify(result))
    }
    assert(!result.failure, result.failure)
}
