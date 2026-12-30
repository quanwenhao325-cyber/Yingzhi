const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const vm = require('node:vm')

// 与 test_evidence.js 相同的方式加载单文件编辑器，只取纯函数。
function loadEditor(prefs = {}) {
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
        setInterval() {},
        localStorage: {
            getItem: k => prefs[k] ?? null,
            setItem: (k, v) => { prefs[k] = v }
        }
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

test('首次打开和旧付费偏好均不会自动启用付费配音', () => {
    for (const legacy of [undefined, 'doubao', 'stella', 'tide', 'nope', ['doubao']]) {
        const context = loadEditor({'yingzhi.voicePref': JSON.stringify(legacy)})
        assert.equal(vm.runInContext('defaults.speaker', context), 'local')
        assert.equal(vm.runInContext("$('defaultVoice').value", context), 'local')
        assert.equal(vm.runInContext("preferredVoice('free')", context), 'local')
    }
})

test('各模式记住自己的音色，切换模式不改写付费草稿', () => {
    const c = loadEditor({'yingzhi.voicePref': JSON.stringify('warm')})
    assert.equal(vm.runInContext('preferredVoice()', c), 'warm')
    vm.runInContext("d={speaker:'doubao'}; rememberVoice('bright'); creation='smart'; rememberVoice('stella')", c)
    assert.equal(vm.runInContext("preferredVoice('free')", c), 'bright')
    assert.equal(vm.runInContext("preferredVoice('smart')", c), 'stella')
    assert.equal(vm.runInContext("preferredVoice('premium')", c), 'doubao')
    assert.equal(vm.runInContext("d.speaker", c), 'doubao')
    assert.equal(vm.runInContext("voiceAllowed('doubao', 'smart')", c), false)
    assert.equal(vm.runInContext("voiceAllowed('doubao-male', 'premium')", c), true)
})

test('连接全部服务后仍走免费入口，旧付费音色不能经隐藏字段进入免费请求', () => {
    const c = loadEditor()
    vm.runInContext(`
        config={status:{connected:true,image:{configured:true},doubao:{configured:true}}}
        $('engine').value='public'; $('question').value='极光'; $('note').value=''
        $('defaultVoice').value='doubao'
    `, c)
    assert.equal(vm.runInContext('requestData().engine', c), 'public')
    assert.equal(vm.runInContext('selectedVoice()', c), 'local')
    assert.equal(vm.runInContext("creation='smart';requestData().engine",c),'deepseek')
    assert.equal(vm.runInContext('selectedVoice()', c), 'local')
})

test('免费体验无需配置，智能创作只依赖 DeepSeek，精品只提示缺项', () => {
    const missing = vm.runInContext('missingServices', loadEditor())
    assert.deepEqual([...missing('free', {})], [])
    assert.deepEqual([...missing('smart', {})], ['ds'])
    assert.deepEqual([...missing('smart', {connected:true})], [])
    assert.deepEqual([...missing('premium', {connected:true})], ['image','speech'])
    assert.deepEqual([...missing('premium', {connected:true,doubao:{configured:true}})], ['image'])
    assert.deepEqual([...missing('premium', {connected:true,doubao:{configured:true},image:{configured:true}})], [])
})

test('只在免费模式精确匹配内置题，不覆盖资料、相似问题或复用旧成片', () => {
    const c=loadEditor()
    vm.runInContext("config={lessons:{rain:{topic:'彩虹是怎么形成的？',scenes:[{title:'光'}],movie:'old',cuts:[1]}}}",c)
    const starter=vm.runInContext('starterFor',c)
    const req={topic:'彩虹是怎么形成的?',engine:'public'}
    const data=starter(req)
    assert.equal(data.kind,'rain')
    assert.ok(!data.movie && !data.cuts)
    data.scenes[0].title='新标题'
    assert.equal(starter(req).scenes[0].title,'光')
    for (const other of [{engine:'deepseek'}, {note:'用户原文'}, {topic:'彩虹的形状'}, {engine:'local'}])
        assert.equal(starter({...req,...other}),undefined)
})

test('批量插画保留已有图、视频与手动指定的图解', () => {
    const filter = vm.runInContext('unillustrated', loadEditor())
    const missing = {text:'还没配图'}
    assert.deepEqual(filter([{asset:'clip'}, {photos:[{}]}, {diagramOnly:true}, missing]),[missing])
})

test('拒绝批量生图时请求数为零，第二张失败后保留第一张并停止', async () => {
    const c=loadEditor()
    vm.runInContext(`
        d={topic:'光',scenes:['一','二','三'].map(text=>({text,title:text}))}
        config={status:{image:{configured:true,provider:'seedream',price_yuan:.13}}}
        let calls=0, saves=0
        confirm=()=>false
        chooseTab=lock=editor=invalidate=()=>{}
        drafts.edit=()=>{}
        drafts.save=()=>{saves++;return true}
        api=async()=>{if(++calls>1) throw Error('超过预算');return {id:'ok'}}
    `,c)
    assert.equal(await vm.runInContext('paintBatch()',c),false)
    assert.equal(vm.runInContext('calls',c),0)
    await assert.rejects(vm.runInContext('confirm=()=>true;paintBatch()',c),/超过预算/)
    assert.equal(vm.runInContext('calls',c),2)
    assert.equal(vm.runInContext('saves',c),1)
    assert.equal(vm.runInContext('d.scenes[0].asset',c),'ok')
    assert.equal(vm.runInContext('unillustrated(d.scenes).length',c),2)
    assert.equal(vm.runInContext("$('stopPaint').hidden",c),true)
})

test('音色标签标注免费/付费与成本量级', () => {
    const context = loadEditor()
    const voices = vm.runInContext('voices', context)
    for (const id of ['doubao', 'doubao-male', 'warm', 'bright', 'calm', 'young', 'bold', 'duo', 'local', 'stella', 'tide', 'english'])
        assert.match(voices[id], /免费|付费/, id)
    assert.match(voices.doubao, /¥0\.09–0\.17/)
})
