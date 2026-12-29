const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const vm = require('node:vm')

// 与 test_evidence.js 相同的方式加载单文件编辑器，只取纯函数。
function loadEditor() {
    const elements = new Map()
    const element = id => {
        if (!elements.has(id)) elements.set(id, {
            id, dataset: {}, parentElement: {}, add() {}, addEventListener() {}
        })
        return elements.get(id)
    }
    const context = vm.createContext({
        structuredClone, Blob, clearTimeout,
        Option: class {},
        document: { getElementById: element, querySelectorAll: () => [], addEventListener() {} },
        window: { addEventListener() {}, removeEventListener() {} },
        fetch: () => new Promise(() => {}),
        setInterval() {}
    })
    vm.runInContext(readFileSync(require.resolve('./lab.js'), 'utf8'), context)
    return context
}
const uniqueTopic = vm.runInContext('uniqueTopic', loadEditor())

test('导入重名作品自动加后缀，不覆盖现有草稿', () => {
    assert.equal(uniqueTopic('极光', []), '极光')
    assert.equal(uniqueTopic('极光', ['黑洞']), '极光')
    assert.equal(uniqueTopic('极光', ['极光']), '极光（导入）')
    assert.equal(uniqueTopic('极光', ['极光', '极光（导入）']), '极光（导入2）')
    assert.equal(
        uniqueTopic('极光', ['极光', '极光（导入）', '极光（导入2）']),
        '极光（导入3）')
})

test('新建项目默认配音为豆包 Vivi', () => {
    const context = loadEditor()
    assert.equal(vm.runInContext('defaults.speaker', context), 'doubao')
    assert.equal(
        vm.runInContext("document.getElementById('defaultVoice').value", context),
        'doubao'
    )
})
