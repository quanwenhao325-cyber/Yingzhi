const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const vm = require('node:vm')

// Load the actual single-script editor without starting the server or fetching data.
// Stub only the elements needed for event registration and the draft indicators.
function loadEditor() {
    const elements = new Map()
    const listeners = new Map()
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
        window: {
            addEventListener: (type, fn) => listeners.set(type, fn),
            removeEventListener: type => listeners.delete(type)
        },
        fetch: () => new Promise(() => {}),
        setInterval() {}
    })
    vm.runInContext(readFileSync(require.resolve('./lab.js'), 'utf8'), context)
    return { context, element, listeners }
}
const ProjectDrafts = vm.runInContext('ProjectDrafts', loadEditor().context)

const project = id => ({ id, topic: '同名作品', scenes: [{ text: id }] })

function setup() {
    const events = []
    const storage = {
        value: null,
        writes: 0,
        getItem(key) {
            assert.equal(key, 'yingzhi.shelf')
            return this.value
        },
        setItem(key, value) {
            assert.equal(key, 'yingzhi.shelf')
            if (this.full) throw new DOMException('Full', 'QuotaExceededError')
            this.value = value
            this.writes++
        }
    }
    let now = 0
    const tasks = new Map()
    const clock = {
        setTimeout(fn, delay) {
            tasks.set(fn, now + delay)
            return fn
        },
        clearTimeout(fn) { tasks.delete(fn) },
        tick(ms) {
            now += ms
            for (const [fn, due] of tasks) {
                if (due <= now) {
                    tasks.delete(fn)
                    fn()
                }
            }
        }
    }
    const drafts = new ProjectDrafts((state, error) => events.push([state, error?.name]), () => storage, clock)
    drafts.open(project('A'))
    function type(text) {
        drafts.edit(0, 'script/0')
        drafts.project.scenes[0].text = text
    }
    function warned() {
        const event = { preventDefault() { this.prevented = true } }
        drafts.beforeUnload(event)
        return !!(event.prevented && event.returnValue)
    }
    return { drafts, storage, events, clock, type, warned }
}

test('最后一次输入满两秒才写入，保存成功解除离开提醒', () => {
    const { type, clock, drafts, events, storage, warned } = setup()
    assert.equal(warned(), false)
    type('改')
    clock.tick(1800)
    type('改好了')
    clock.tick(1999)
    assert.equal(storage.writes, 0)
    assert.equal(events.at(-1)[0], '保存中')
    assert.equal(warned(), true)
    clock.tick(1)
    assert.equal(events.at(-1)[0], '已保存')
    assert.equal(storage.writes, 1)
    assert.equal(warned(), false)
    assert.equal(drafts.shelf()[0].scenes[0].text, '改好了')
    assert.equal(drafts.steps.length, 1)
})

test('切换同名作品前立即写入，每部作品的撤销记录独立', () => {
    const { drafts, clock, type, storage } = setup()
    type('甲')
    drafts.open(project('B'))
    assert.equal(drafts.shelf()[0].scenes[0].text, '甲')
    assert.equal(drafts.undo(), undefined)
    clock.tick(1500)
    type('乙')
    clock.tick(500)
    assert.equal(storage.writes, 1)
    drafts.open(drafts.shelf().find(p => p.id === 'A'), true)
    assert.equal(drafts.undo().project.scenes[0].text, 'A')
    assert.equal(drafts.shelf().find(p => p.id === 'B').scenes[0].text, '乙')
    drafts.open(drafts.shelf().find(p => p.id === 'B'), true)
    assert.equal(drafts.undo().project.scenes[0].text, 'B')
    assert.equal(drafts.shelf().length, 2)
})

test('撤销立即写入，刷新读取撤销后的版本，旧计时器不会覆盖它', () => {
    const { drafts, storage, clock, type, warned } = setup()
    type('保留')
    clock.tick(2000)
    type('撤销这句')
    drafts.undo()
    const fresh = new ProjectDrafts(() => {}, () => storage, clock)
    fresh.open(fresh.shelf()[0], true)
    assert.equal(fresh.project.scenes[0].text, '保留')
    assert.equal(fresh.steps.length, 0)
    assert.equal(warned(), false)
    clock.tick(3000)
    assert.equal(storage.writes, 2)
    assert.equal(fresh.shelf()[0].scenes[0].text, '保留')
})

test('保留最近二十步，撤销恢复分镜顺序、选中位置与配音设置', () => {
    const { drafts } = setup()
    for (let i = 1; i <= 21; i++) {
        drafts.edit(i - 1)
        drafts.project.scenes.push({ text: String(i) })
        drafts.project.speed = i % 2 ? 1 : 1.15
    }
    for (let i = 20; i >= 1; i--) {
        const step = drafts.undo()
        assert.equal(step.index, i)
        assert.equal(step.project.scenes.at(-1).text, String(i))
        assert.equal(step.project.speed, i % 2 ? 1 : 1.15)
    }
    assert.equal(drafts.undo(), undefined)
    assert.equal(drafts.shelf()[0].scenes.length, 2)
})

test('容量不足保留当前内容和旧存档，阻止换作品，释放空间后可以重试', () => {
    const { storage, drafts, type, events, clock, warned } = setup()
    drafts.save()
    storage.full = true
    type('待导出的最新内容')
    clock.tick(2000)
    assert.deepEqual(events.at(-1), ['保存失败', 'QuotaExceededError'])
    assert.equal(drafts.open(project('B')), false)
    assert.equal(drafts.project.id, 'A')
    assert.equal(drafts.project.scenes[0].text, '待导出的最新内容')
    assert.equal(drafts.shelf()[0].scenes[0].text, 'A')
    assert.equal(warned(), true)
    storage.full = false
    assert.equal(drafts.save(), true)
    assert.equal(warned(), false)
    assert.equal(drafts.shelf()[0].scenes[0].text, '待导出的最新内容')
})

test('手动保存允许暂时留空的旁白，保留其他页面新写入的作品', () => {
    const { drafts, storage, clock, type } = setup()
    type('')
    storage.value = JSON.stringify([project('B')])
    drafts.save()
    clock.tick(2000)
    assert.equal(storage.writes, 1)
    assert.deepEqual(Array.from(drafts.shelf(), p => p.scenes[0].text), ['', 'B'])
})

test('作品库数据异常时不以空列表覆盖，撤销失败仍提醒离开', () => {
    const { storage, drafts, type, warned } = setup()
    storage.value = 'malformed'
    type('第一步')
    drafts.undo()
    assert.equal(warned(), true)
    assert.equal(storage.value, 'malformed')
    assert.equal(drafts.project.scenes[0].text, 'A')
})

test('编辑器写满后显示导出入口，备份含未落盘的旁白，重试成功才解除提醒', async () => {
    const { context, element, listeners } = loadEditor()
    const { storage, clock } = setup()
    Object.assign(context, { localStorage: storage, project: project('A'), fakeClock: clock })
    // Exercise the same input handler, leaving preview/encoding out of the test.
    vm.runInContext('drafts.clock = fakeClock; install(project, true); invalidate = () => {}', context)
    storage.full = true
    element('script').oninput({ target: { value: '待备份' } })
    assert.equal(element('saveState').textContent, '保存中')
    assert.ok(listeners.has('beforeunload'))
    clock.tick(2000)
    assert.equal(element('saveState').textContent, '保存失败')
    assert.equal(element('saveAlert').hidden, false)
    assert.match(element('saveProblem').textContent, /存储已满.*导出项目 JSON/)
    assert.ok(listeners.has('beforeunload'))
    const backup = vm.runInContext('projectJSON()', context)
    assert.equal(JSON.parse(await backup.text()).scenes[0].text, '待备份')
    storage.full = false
    element('library').hidden = true
    await element('retrySave').onclick()
    assert.equal(element('saveState').textContent, '已保存')
    assert.equal(element('saveAlert').hidden, true)
    assert.equal(listeners.has('beforeunload'), false)
    assert.equal(JSON.parse(storage.value)[0].scenes[0].text, '待备份')
})

function finishScenario(active, shelf, snapshot) {
    const {context} = loadEditor()
    let saved = JSON.stringify(shelf)
    Object.assign(context, {
        current: active, snapshot, crypto: {randomUUID: () => 'copy'},
        localStorage: {getItem: () => saved, setItem: (_, value) => saved=value},
        window: {addEventListener(){}, removeEventListener(){}}
    })
    vm.runInContext(`
        notify = editor = showJobNotice = () => {}
        d = current
        drafts.open(d, true)
        finishJob('movieA', {project:snapshot, cuts:[0,4], fallbacks:[{scene:1,part:2}]})
    `, context)
    return JSON.parse(saved)
}

test('跟踪另一个作品的任务时同名或异名都不会把旧片放进当前草稿', () => {
    for (const topic of ['同名作品', '另一作品']) {
        const active = {...project('B'),topic}
        const saved = finishScenario(active, [active, project('A')], project('A'))
        assert.equal(active.movie, undefined)
        assert.equal(saved.find(x=>x.id==='B').movie, undefined)
        assert.equal(saved.find(x=>x.id==='A').movie, 'movieA')
    }
})

test('继续旧版时保留同一作品的新旁白和其他标签页的编辑', () => {
    const edited = {...project('A'),scenes:[{text:'改写版'}]}
    for (const active of [edited, project('A')]) {
        const saved = finishScenario(active, [edited], project('A'))
        assert.equal(saved[0].id, 'copy')
        assert.equal(saved[0].scenes[0].text, 'A')
        assert.equal(saved[0].movie, 'movieA')
        assert.deepEqual(saved[1], edited)
    }
})

test('相同快照正常保存并带回替代段记录', () => {
    const [completed] = finishScenario(project('A'), [project('A')], project('A'))
    assert.equal(completed.movie, 'movieA')
    assert.equal(completed.voiceWarnings[0].part, 2)
})

test('画面页区分词级、分句与估算时间', () => {
    const {context} = loadEditor()
    const describe = vm.runInContext('cueDescription',context)
    const s = {diagram:'flow',labels:['收音','反相','叠加']}
    const cue = {mode:'phrase',steps:[1,3.01,6.25]}
    assert.match(describe(s,cue),/录音分句时间.*收音 1.00 秒.*叠加 6.25 秒/)
    assert.match(describe(s,{...cue,mode:'even'}),/可见时长估算/)
    assert.match(describe(s,{...cue,mode:'word'}),/词级时间/)
    assert.equal(describe(s,null),'')
})

test('本镜微调限幅、可恢复自动，时间报告显示调整状态', () => {
    const {context,element} = loadEditor()
    vm.runInContext("d={scenes:[{diagram:'flow',labels:['收音']},{}]}; at=0; drafts.edit=()=>{}; invalidate=()=>{}",context)
    const field = element('cueShift')
    for (const [value,expected] of [['-0.2',-.2],['3',1],['-3',-1],['',0]]) {
        field.oninput({target:{value}})
        field.onchange()
        assert.equal(field.value,expected)
        const report = vm.runInContext("cueDescription(d.scenes[0],{mode:'phrase',steps:[1]})",context)
        assert.equal(report.includes('微调'),Boolean(expected))
    }
    assert.equal(vm.runInContext("d.scenes.some(s=>'cueShift' in s)",context),false)
})
