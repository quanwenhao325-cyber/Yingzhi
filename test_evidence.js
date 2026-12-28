const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const vm = require('node:vm')

// 与 test_autosave.js 相同的方式加载单文件编辑器，只取证据核对的纯函数。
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
const context = loadEditor()
const sceneEvidence = vm.runInContext('sceneEvidence', context)
const bestEvidenceSentence = vm.runInContext('bestEvidenceSentence', context)
const highlightEvidence = vm.runInContext('highlightEvidence', context)

const source = {
    title: '极光',
    via: '维基百科 · zh',
    url: 'https://example.org/aurora',
    text: '极光是高纬度地区夜晚常见的大气发光现象。太阳风中的带电粒子进入地球磁场后，激发高层大气分子发光。'
}

test('选出与旁白最相关的来源原句', () => {
    const best = bestEvidenceSentence('带电粒子激发高层大气分子，于是发光。', source.text)
    assert.match(best.sentence, /带电粒子/)
    assert.ok(best.score >= 0.15)
})

test('有引用且重叠正常时为 ok', () => {
    const check = sceneEvidence(
        { text: '极光出现在高纬度地区夜空。', refs: [1] }, [source])
    assert.equal(check.state, 'ok')
    assert.equal(check.items[0].n, 1)
})

test('无引用或引用失效时为 none', () => {
    assert.equal(sceneEvidence({ text: '极光。', refs: [] }, [source]).state, 'none')
    assert.equal(sceneEvidence({ text: '极光。', refs: [9] }, [source]).state, 'none')
    assert.equal(sceneEvidence({ text: '极光。' }, []).state, 'none')
})

test('与来源无关的旁白判为低重叠需核对', () => {
    const check = sceneEvidence(
        { text: '深海热泉附近生活着管状蠕虫。', refs: [1] }, [source])
    assert.equal(check.state, 'low')
    assert.ok(check.score < 0.15)
})

test('高亮转义来源文本，不注入 HTML', () => {
    const best = bestEvidenceSentence('极光发光', '<script>极光</script>会发光。')
    const html = highlightEvidence(best.sentence, best.matched)
    assert.ok(!html.includes('<script>'))
    assert.ok(html.includes('&lt;script&gt;'))
    assert.ok(html.includes('<mark>极光</mark>'))
})
