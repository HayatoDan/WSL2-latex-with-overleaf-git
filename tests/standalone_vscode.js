// Run inside the isolated Windows extension host with a synthetic NTFS project.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createRequire } = require('node:module')
const { setTimeout: sleep } = require('node:timers/promises')
const vscode = require('vscode')

async function until(predicate, name, timeout = 20000) {
    const deadline = Date.now() + timeout
    while (Date.now() < deadline) {
        if (await predicate()) return
        await sleep(40)
    }
    throw new Error('Timeout: ' + name)
}

exports.run = async function ({ checkStop = true } = {}) {
    const dir = vscode.workspace.workspaceFolders[0].uri
    const file = (...parts) => vscode.Uri.joinPath(dir, ...parts)
    const root = file('doc', 'main.tex')
    const child = file('doc', 'parts', 'detail.tex')
    const pdf = file('doc', 'build', 'main.pdf')
    const sync = file('doc', 'build', 'main.synctex.gz')
    const pause = file('doc', 'stop-test')
    const ready = file('doc', 'build', 'stop-ready')
    const done = file('doc', 'build', 'stop-done')
    const result = {}
    try {
        assert(process.platform === 'win32' && !vscode.env.remoteName)
        const ext = vscode.extensions.getExtension('James-Yu.latex-workshop')
        await ext.activate()
        result.versions = [vscode.version, ext.packageJSON.version]
        const entry = path.resolve(ext.extensionPath, ext.packageJSON.main).toLowerCase()
        const loaded = Object.keys(require.cache).find(name => name.toLowerCase() === entry)
        assert(loaded)
        const fromExtension = createRequire(loaded)
        const { lw } = fromExtension('./lw.js')
        const { executor } = fromExtension('./compile/executor.js')
        const worker = fromExtension('./locate/synctex/worker.js')
        const manager = fromExtension('./preview/viewer/pdfviewermanager.js')

        let builds = 0
        let pages = 0
        lw.event.on(lw.event.BuildDone, () => builds++)
        lw.event.on(lw.event.ViewerPageLoaded, () => pages++)
        await vscode.window.showTextDocument(root)
        await vscode.commands.executeCommand('latex-workshop.build')
        await until(() => builds && fs.existsSync(pdf.fsPath), 'manual build', 60000)
        await vscode.commands.executeCommand('latex-workshop.view')
        await until(() => manager.getClients(pdf)?.size, 'PDF tab connection')
        const client = manager.getClients(pdf).values().next().value
        const send = client.send
        let forward
        let refreshes = 0
        client.send = function (message) {
            if (message.type === 'synctex') forward = message.data
            if (message.type === 'refresh') refreshes++
            return send.call(this, message)
        }

        const editor = await vscode.window.showTextDocument(child)
        const add = text => editor.edit(edit => edit.insert(new vscode.Position(1, 0), text))
        const oldPdf = fs.statSync(pdf.fsPath).mtimeMs
        const oldBuilds = builds
        const oldPages = pages
        assert(await add('Interim edit. '))
        assert(await editor.document.save())
        assert(await editor.edit(edit => edit.replace(new vscode.Range(1, 0, 1, 'Interim edit. '.length), 'Latest edit marker. ')))
        assert(await editor.document.save())
        await until(() => builds > oldBuilds && refreshes > 0 &&
            fs.statSync(pdf.fsPath).mtimeMs > oldPdf && !executor.running,
            'PDF refresh sent after consecutive saves', 60000)
        fs.copyFileSync(pdf.fsPath, file('doc', 'build', 'rapid-save.pdf').fsPath)
        result.saveAndPdf = true
        result.pageLoadEventAfterSave = pages > oldPages
        result.sync = {}
        try {
            for (const parts of [['detail.tex'], ['other', 'detail.tex'], ['日本語 (sample).tex']]) {
                const target = file('doc', 'parts', ...parts)
                const text = await vscode.window.showTextDocument(target)
                const position = new vscode.Position(1, 0)
                text.selection = new vscode.Selection(position, position)
                const record = await worker.syncTeXToPDF(2, target.fsPath, pdf)
                assert(record, 'missing SyncTeX coordinates for ' + parts.join('/'))
                forward = undefined
                await vscode.commands.executeCommand('latex-workshop.synctex')
                await until(() => forward, 'forward command sent SyncTeX to PDF tab')
                const back = await worker.syncTeXToTeX(record.page, record.x + 2, record.y - 1, pdf)
                assert(back?.line === 2 && vscode.Uri.file(back.input).fsPath === target.fsPath,
                    'wrong reverse SyncTeX path or line for ' + parts.join('/'))
                await vscode.window.showTextDocument(root)
                await lw.locate.synctex.toTeX({ page: record.page, pos: [record.x + 2, record.y - 1],
                    textBeforeSelection: '', textAfterSelection: '' }, pdf)
                assert.equal(vscode.window.activeTextEditor.document.uri.fsPath, target.fsPath)
                assert.equal(vscode.window.activeTextEditor.selection.active.line, 1)
                result.sync[parts.join('/')] = true
            }
        } finally {
            client.send = send
        }

        const errorEditor = await vscode.window.showTextDocument(child)
        const invalid = '\\UndefinedStandalone '
        const beforeRecovery = builds
        const errors = () => vscode.languages.getDiagnostics(child).filter(d =>
            d.severity === vscode.DiagnosticSeverity.Error)
        assert(await errorEditor.edit(edit => edit.insert(new vscode.Position(1, 0), invalid)))
        assert(await errorEditor.document.save())
        try {
            await until(() => errors().some(d => d.range.start.line === 1) && !fs.existsSync(sync.fsPath),
                'child diagnostic and failed-build SyncTeX cleanup', 60000)
        } finally {
            assert(await errorEditor.edit(edit => edit.delete(new vscode.Range(1, 0, 1, invalid.length))))
            assert(await errorEditor.document.save())
        }
        await until(() => builds > beforeRecovery && !executor.running &&
            !errors().length && fs.existsSync(sync.fsPath), 'recovery build', 60000)
        result.errorRecovery = true

        if (checkStop) {
            fs.writeFileSync(pause.fsPath, '')
            try {
                const activeBuild = vscode.commands.executeCommand('latex-workshop.build')
                await until(() => fs.existsSync(ready.fsPath), 'slow build reached container', 30000)
                await vscode.commands.executeCommand('latex-workshop.kill')
                await activeBuild
            } finally {
                fs.rmSync(pause.fsPath, { force: true })
            }
            assert(!fs.existsSync(done.fsPath), 'cancelled latexmk ran to completion')
            // The launcher also checks the Docker Engine for residual containers.
            result.stopCommand = true
        }
    } catch (error) {
        result.failure = String(error.message).replaceAll(dir.fsPath, '<fixture>')
    } finally {
        fs.writeFileSync(path.join(__dirname, path.basename(dir.fsPath) + '.json'), JSON.stringify(result))
    }
    assert(!result.failure, result.failure)
}
