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

const englishSource = {
    title: 'Why is the sky blue?',
    via: '本地导入',
    url: '',
    text: 'Sunlight is made of many colors. Air molecules scatter blue light more strongly than other colors, so the sky looks blue during the day.'
}

test('跨语言来源分类为无法自动核对，不计警告', () => {
    const check = sceneEvidence(
        { text: '空气分子散射蓝光更强，所以白天天空看起来是蓝色的。', refs: [1] },
        [englishSource])
    assert.equal(check.state, 'cross')
    assert.equal(check.items[0].cross, true)
})

test('混合来源时按同语言来源判定', () => {
    const check = sceneEvidence(
        { text: '极光出现在高纬度地区夜空。', refs: [1, 2] },
        [englishSource, source])
    assert.equal(check.state, 'ok')
})

test('开场提问镜豁免，不计警告', () => {
    assert.equal(sceneEvidence(
        { text: '为什么夜空会亮起彩色的光？', refs: [1], role: 'ask' }, [source]).state, 'hook')
    assert.equal(sceneEvidence(
        { text: '你见过这样的夜空吗？', refs: [1] }, [source]).state, 'hook')
})

test('含数字的疑问句不豁免，数字无据保持警告', () => {
    const check = sceneEvidence(
        { text: '为什么极光常出现在北纬 67 度附近？', refs: [1], role: 'ask' }, [source])
    assert.equal(check.state, 'low')
    assert.deepEqual([...check.missingNumbers], ['67'])
})

test('改写句数字全命中且关键词有命中时降为弱对应', () => {
    const rich = {
        title: '极光', via: '维基百科 · zh', url: '',
        text: '极光多出现在南北纬 67 度附近的极光卵区域。太阳风带电粒子受地磁场引导进入高层大气，与氧原子碰撞后发出绿光。'
    }
    const check = sceneEvidence(
        { text: '冬夜站在雪原上抬头望去，67 度一带的天幕泛着绿意，那是带电粒子与氧原子相遇后留下的光痕，缓缓流动又悄然散开。', refs: [1] }, [rich])
    assert.ok(check.score < 0.15, 'score=' + check.score)
    assert.equal(check.state, 'weak')
})

test('数字在来源中找不到时保持警告，即使重叠不低', () => {
    const check = sceneEvidence(
        { text: '极光出现在高纬度地区，亮度可达 9999 坎德拉。', refs: [1] }, [source])
    assert.equal(check.state, 'low')
    assert.deepEqual([...check.missingNumbers], ['9999'])
})

test('无引用陈述句保持警告', () => {
    assert.equal(sceneEvidence(
        { text: '极光是带电粒子激发大气分子发光。', refs: [] }, [source]).state, 'none')
})
