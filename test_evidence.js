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

const semanticFlags = vm.runInContext('semanticFlags', context)

test('单位伪冲突被标记且降级为弱对应', () => {
    const src = { title: '珠峰', via: '维基', url: '', text: '珠穆朗玛峰每年长高约4毫米，不同来源说法不一。' }
    const scene = { text: '珠峰每年长高多少？有来源说0.4厘米，也有来源说4毫米，两种说法不一致。', refs: [1] }
    const flags = semanticFlags(scene, [src])
    assert.ok(flags.some(f => f.includes('伪冲突')), flags.join())
    assert.notEqual(sceneEvidence(scene, [src]).state, 'ok')
})

test('真冲突不误报伪冲突', () => {
    const src = { title: 'x', via: 'y', url: '', text: '高度说法不一。' }
    const flags = semanticFlags(
        { text: '有来源说每年长高4毫米，也有来源说9毫米，两种说法不一致。', refs: [1] }, [src])
    assert.ok(!flags.some(f => f.includes('伪冲突')))
})

test('表述比来源更肯定被标记', () => {
    const src = { title: 'x', via: 'y', url: '', text: '研究表明，这种物质可能与睡眠改善有关，尚不明确。' }
    const flags = semanticFlags(
        { text: '这种物质必然改善睡眠，证据已经证明了这一点。', refs: [1] }, [src])
    assert.ok(flags.some(f => f.includes('更肯定')), flags.join())
})

test('无来源因果填充句被标记', () => {
    const src = { title: '充电', via: '新闻', url: '', text: '该机型在更新后限制了充电功率，用户可以在设置中关闭此功能。' }
    const flags = semanticFlags(
        { text: '因为电池在充电时会产生大量热量，所以系统必须降低电流来保护电芯寿命。', refs: [1] }, [src])
    assert.ok(flags.some(f => f.includes('因果句')), flags.join())
})

test('以个例代普遍被标记', () => {
    const src = { title: 'Pixel 新闻', via: '新闻', url: '', text: 'Pixel 手机更新后充电变慢，Pixel 用户反馈明显。' }
    const flags = semanticFlags(
        { text: '手机充电变慢是因为 Pixel 的策略，Pixel 会在夜间限制功率，大家的手机都这样。', refs: [1] },
        [src], '为什么手机充电到80%以后就变慢了')
    assert.ok(flags.some(f => f.includes('个例')), flags.join())
})

test('含因果论断的疑问句不再豁免为 hook', () => {
    const check = sceneEvidence(
        { text: '为什么天空是蓝色的？因为空气分子散射蓝光最强。', refs: [1], role: 'ask' },
        [source])
    assert.notEqual(check.state, 'hook')
})

const projectSemanticFlags = vm.runInContext('projectSemanticFlags', context)

test('摘要/提醒中的单位伪冲突被标记', () => {
    const flags = projectSemanticFlags({
        topic: '珠峰多高', sources: [],
        caveat: '不同来源说法不一：每年约4毫米（0.4厘米），也有文章给出年抬升0.4厘米，材料内部存在冲突。'
    })
    assert.ok(flags.some(f => f.includes('伪冲突')), flags.join())
})

test('来源以单个品牌个例为主被标记', () => {
    const flags = projectSemanticFlags({
        topic: '为什么手机充电变慢', summary: '', caveat: '',
        sources: [
            { title: 'Pixel 充电变慢官方回应' }, { title: 'Google Pixel 限制充电' },
            { title: 'Pixel 80% 充电瓶颈' }, { title: '锂电池充电原理' }
        ]
    })
    assert.ok(flags.some(f => f.includes('Pixel')), flags.join())
})

function checkPair(source, text, extra = {}) {
    return sceneEvidence({text, refs: [1], ...extra}, [{text: source}])
}

test('带符号的量、单位和等值换算分别核对', () => {
    const src = '样本的平均直径为4毫米。'
    assert.equal(checkPair(src, '样本的平均直径为4厘米。').state, 'low')
    assert.equal(checkPair(src, '样本的平均直径为0.4厘米。').state, 'ok')
    assert.equal(checkPair('气温降到−18℃。', '气温降到18℃。').state, 'low')
    assert.equal(checkPair('样本质量为1,200毫克。', '样本质量为1.2克。').state, 'ok')
    assert.equal(checkPair('总用时为2分钟。', '总用时为120秒。').state, 'ok')
    assert.equal(checkPair('总用时为2分钟。', '总用时为2米。').state, 'low')
    assert.equal(checkPair('样本占比为-0.5%。', '样本占比为0.5%。').state, 'low')
    assert.equal(checkPair('水温为3～5℃。', '水温为3～5厘米。').state, 'low')
    assert.equal(checkPair('水温为3～5℃。', '水温为5℃。').state, 'low')
    assert.equal(checkPair('总用时为2小时。', '总用时为120分钟。').state, 'ok')
})

test('相反的意思、互换对象和追加论断不会被高重叠掩盖', () => {
    const src = '声音不能在真空中传播。'
    assert.equal(checkPair(src, src).state, 'ok')
    for (const [a,b] of [
        [src, '声音能在真空中传播。'],
        ['在可见光范围内，蓝光的波长比红光短。', '在可见光范围内，蓝光的波长比红光长。'],
        ['甲组的样本有12个，乙组的样本有38个。','甲组的样本有38个，乙组的样本有12个。'],
        ['车速比昨天快。','车速比昨天慢。'],
        ['月球本身不发光。','月球自己发光。你见过月亮吗？'],
        ['月球绕着地球运动。','月球绕着地球运动。月球自己发光。']
    ]) {
        const r = checkPair(a, b)
        assert.equal(r.state, 'low', b)
        assert.ok(r.flags.length, b)
    }
    assert.equal(checkPair('甲组12个，乙组38个。','乙组38个，甲组12个。').state, 'ok')
    assert.equal(checkPair('声音不能在真空中传播。','声音能在真空中传播。',{role:'ask'}).state,'low')
    assert.equal(checkPair('月球绕着地球运动。','月球绕着地球运动。你见过月亮吗？').state, 'ok')
})
