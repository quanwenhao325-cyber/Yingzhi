const $ = id => document.getElementById(id)
const symbols = {
    folder: 'M3 19V5h7l2 3h9v11Z',
    save: 'M4 20V4h12l4 4v12ZM8 20v-7h8v7M8 4v5h7V4',
    undo: 'M9 5 4 10l5 5M4 10h10a6 6 0 0 1 6 6v3',
    help: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2l-2 2v1M12 17v.2',
    spark: 'M10 3c0 6 3 9 8 9-5 0-8 3-8 9 0-6-3-9-8-9 5 0 8-3 8-9ZM19 2v6m-3-3h6',
    sliders: 'M3 6h4m4 0h10M3 18h10m4 0h4M7 3h4v6H7ZM13 15h4v6h-4Z',
    layers: 'M2 8l10-5 10 5-10 5ZM3 13l9 4 9-4M3 17l9 4 9-4',
    download: 'M12 3v12m-5-5 5 5 5-5M3 15v5h18v-5',
    upload: 'M12 16V3m-5 5 5-5 5 5M3 15v5h18v-5',
    movie: 'M3 4h18v16H3ZM3 9h18M9 4l-3 5m9-5-3 5m8-5-3 5M10 12v5l5-2.5Z',
    text: 'M3 5h18v14H3ZM6 12h4m4 0h4M6 15h12',
    play: 'M6 4v16l14-8Z',
    pause: 'M7 4h3v16H7ZM15 4h3v16h-3Z',
    volume: 'M3 9h4l5-5v16l-5-5H3ZM16 8q4 4 0 8m3-11q7 7 0 14',
    silent: 'M3 9h4l5-5v16l-5-5H3ZM16 9l6 6m0-6-6 6',
    full: 'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',
    trash: 'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7'
}

function icon(el, name) {
    el.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" fill="' + (['play', 'pause'].includes(name) ? 'currentColor' : 'none') + '" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7"><path d="' + symbols[name] + '"/></svg>'
}
const pad = i => String(i).padStart(2, '0'),
    clock = s => pad(Math.floor(s / 60)) + ':' + pad(Math.floor(s % 60))

function notify(s) {
    clearTimeout(toastTimer);
    $('toast').hidden = false;
    $('toast').textContent = s;
    toastTimer = setTimeout(() => $('toast').hidden = true, 4500)
}
async function api(url, body, raw = false) {
    const res = await fetch('/' + url, body ? {
        method: 'POST',
        headers: {
            'X-Lab': '1'
        },
        body: raw ? body : JSON.stringify(body)
    } : {})
    if (!res.ok) throw Error((await res.json()).error || '请求失败')
    return ['still', 'cover', 'listen', 'score', 'package/export'].includes(url) ? res.blob() : res.json()
}


Object.assign(symbols, {
    down: symbols.download,
    stars: symbols.spark,
    gear: 'M9 2h6l1 3 4 1 2 5-3 2 1 4-4 4-4-1-4 1-4-4 1-4-3-2 2-5 4-1ZM16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
    back: 'M20 12H4l7-7M4 12l7 7',
    next: 'M4 12h16l-7-7m7 7-7 7',
    mic: 'M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0ZM5 11a7 7 0 0 0 14 0M12 18v4',
    clip: 'M19 10 10 19a5 5 0 0 1-7-7l9-9a4 4 0 1 1 6 6l-8 8a2 2 0 0 1-3-3l8-8',
    globe: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
    book: 'M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15',
    chat: 'M3 4h18v13H9l-6 4Z',
    swap: 'M21 10A9 9 0 0 0 5 6L3 9m0-6v6h6m-6 5a9 9 0 0 0 16 4l2-3m0 6v-6h-6',
    head: 'M3 16v-4a9 9 0 0 1 18 0v4M3 14h5v7H3ZM16 14h5v7h-5Z'
})
document.querySelectorAll('i[data-i]').forEach(el => icon(el, el.dataset.i))
const movie = $('movie'),
    all = s => Array.from(document.querySelectorAll(s))
const opts = ['speaker', 'ratio', 'style', 'speed', 'width', 'music', 'musicLevel', 'captions', 'bilingual', 'host', 'chime']
const defaults = {
    speaker: 'local',
    ratio: '16:9',
    style: 'auto',
    speed: 1,
    width: 1920,
    music: true,
    musicLevel: 100,
    captions: true,
    bilingual: false,
    host: false,
    chime: false
}
let config, d, at = 0,
    toastTimer, previewTimer, busy = false,
    dragged, group = 0
const store = (k, v) => {
    try {
        localStorage.setItem('yingzhi.' + k, JSON.stringify(v));
        return true
    } catch (e) {
        notify('浏览器存储已满，请导出 JSON。');
        return false
    }
}
const get = (k, def) => {
    try {
        return JSON.parse(localStorage.getItem('yingzhi.' + k)) ?? def
    } catch {
        return def
    }
}
const esc = x => String(x ?? '').replace(/[&<>"']/g, z => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
} [z]))
const link = (url, title) => /^https?:\/\//i.test(url) ? '<a rel="noreferrer" target="_blank" href="' + esc(url) + '">' + esc(title) + ' ↗</a>' : esc(title)
const action = fn => async e => {
    try {
        await fn(e)
    } catch (err) {
        notify(err.message || String(err))
    }
}
const handle = (id, fn) => $(id).onclick = action(fn)
const fill = (e, html) => e.innerHTML = html

// Only project data goes to the existing shelf. Undo snapshots stay in this tab.
class ProjectDrafts {
    constructor(onState, storage = () => localStorage, clock = globalThis) {
        this.onState = onState
        this.storage = storage
        this.clock = clock
        this.histories = new Map()
        this.dirty = false
        this.beforeUnload = event => {
            if (!this.dirty) return
            event.preventDefault()
            event.returnValue = true
        }
    }

    open(project, saved = false) {
        if (!this.flush()) return false
        this.project = project
        project.id ||= crypto.randomUUID()
        this.steps = this.histories.get(project.id) || []
        this.group = null
        this.onState(saved ? '已保存' : '未保存')
        return true
    }

    // Called just before a synchronous edit. Continuous typing is one step.
    edit(index, group = null) {
        if (!group || group !== this.group) {
            this.steps.push({ project: structuredClone(this.project), index })
            if (this.steps.length > 20) this.steps.shift()
            this.histories.set(this.project.id, this.steps)
        }
        this.group = group
        this.schedule()
    }

    schedule() {
        this.dirty = true
        this.clock.clearTimeout(this.timer)
        const project = this.project
        this.timer = this.clock.setTimeout(() => {
            if (this.project === project) this.flush()
        }, 2000)
        this.onState('保存中')
    }

    undo() {
        const step = this.steps.pop()
        if (!step) return
        this.project = step.project
        // Cancel the pending write of the superseded edit, even if storage is full.
        this.save()
        return step
    }

    flush() {
        return !this.dirty || this.save()
    }

    shelf() {
        const items = JSON.parse(this.storage().getItem('yingzhi.shelf') ?? '[]')
        if (!Array.isArray(items)) throw Error('作品库格式异常')
        return items
    }

    save() {
        this.clock.clearTimeout(this.timer)
        this.group = null
        const project = this.project
        try {
            const others = this.shelf().filter(item => item.id !== project.id)
            const item = { ...project, saved: new Date().toLocaleDateString() }
            this.storage().setItem('yingzhi.shelf', JSON.stringify([item, ...others]))
        } catch (error) {
            this.dirty = true
            this.onState('保存失败', error)
            return false
        }
        this.dirty = false
        this.onState('已保存')
        return true
    }
}

// Keep only a pointer in this tab. The shelf remains the single saved copy.
function rememberEditor() {
    try {
        sessionStorage.setItem('yingzhi.editor', JSON.stringify({
            id: drafts.project.id,
            index: at,
            open: !$('desk').hidden
        }))
    } catch {} // The project is still available in the library.
}

const drafts = new ProjectDrafts((state, error) => {
    const label = $('saveState')
    if (label.textContent !== state) label.textContent = label.dataset.state = state
    $('undo').disabled = busy || !drafts.steps.length
    if (drafts.dirty) window.addEventListener('beforeunload', drafts.beforeUnload)
    else window.removeEventListener('beforeunload', drafts.beforeUnload)
    // Keep backup available during the next debounce window after a failed save.
    if (state !== '保存中') $('saveAlert').hidden = !error
    if (error) {
        const full = error.name === 'QuotaExceededError' || error.code === 22
        $('saveProblem').textContent = '保存失败。' + (full ? '浏览器存储已满。' : '无法写入浏览器作品库。') + '改动仍在当前页面，请先导出项目 JSON。'
    }
    if (state === '已保存') rememberEditor()
})
handle('backup', () => download((d.topic || '映知草稿') + '.json', projectJSON()))
handle('retrySave', () => {
    if (drafts.save() && !$('library').hidden) library()
})
// 音色全量可选，标签直接标注免费/付费与单条成本量级，
// 用户在首页「偏好 → 默认配音」和工作室「声音 → 旁白音色」
// 两处都能选；选择会记住，下次新建项目沿用。
const voices = {
    doubao: '豆包 Vivi · 自然女声（付费 · 约 ¥0.09–0.17/条）',
    'doubao-male': '豆包云舟 · 自然男声（付费 · 约 ¥0.09–0.17/条）',
    warm: '晓晓 · 温柔女声（微软 · 免费）',
    bright: '晓伊 · 明快女声（微软 · 免费）',
    calm: '云扬 · 沉稳男声（微软 · 免费）',
    young: '云希 · 活力男声（微软 · 免费）',
    bold: '云健 · 有力男声（微软 · 免费）',
    duo: '晓晓 × 云希 · 双人（微软 · 免费）',
    local: '本地女声 · 离线（免费）',
    stella: '海星 · DeepSeek（付费 · 约 ¥0.15/条）',
    tide: '暗潮 · DeepSeek（付费 · 约 ¥0.15/条）',
    english: 'Jenny · 英语（微软 · 免费）',
    mute: '无配音'
}
// Always start free. A configured account or a previous paid voice is not
// consent to use that provider for a new project.
let creation = 'free'
const creationText = {
    free: '无需密钥。用公开资料或自己的讲稿，搭配免费图解与配音。',
    smart: '只需一个 DeepSeek 密钥。AI 检索写稿，搭配免费图库和图解。',
    premium: 'DeepSeek 写稿、AI 逐镜配图、豆包配音。生成插画前确认张数和费用。'
}
const providers = {ds: 'DeepSeek', image: 'AI 插画', speech: '豆包语音'}
function serviceReady(key, state) {
    if (key === 'ds') return !!state?.connected
    return !!state?.[key === 'speech' ? 'doubao' : 'image']?.configured
}
function missingServices(mode, state) {
    const required = mode === 'free' ? [] : mode === 'smart' ? ['ds'] : Object.keys(providers)
    return required.filter(key => !serviceReady(key, state))
}
function voiceAllowed(v, mode) {
    if (typeof v !== 'string' || !Object.hasOwn(voices, v) || v === 'english') return false
    if (mode === 'premium') return v.startsWith('doubao')
    if (['stella', 'tide'].includes(v)) return mode === 'smart'
    return !v.startsWith('doubao')
}
function preferredVoice(mode = 'free') {
    const v = get('voicePref.' + mode, get('voicePref', ''))
    return voiceAllowed(v, mode) ? v : mode === 'premium' ? 'doubao' : 'local'
}
function rememberVoice(v) {
    if (voiceAllowed(v, creation)) store('voicePref.' + creation, v)
}
for (const [id, label] of Object.entries(voices)) $('speaker').add(new Option(label, id))

function selectMode(mode) {
    creation = mode
    for (const btn of all('[data-create]'))
        btn.setAttribute('aria-pressed', String(mode === btn.dataset.create))
    $('modeCopy').textContent = creationText[mode]
    $('sourcePicker').hidden = mode !== 'free'
    const picker = $('defaultVoice')
    picker.options.length = 0
    for (const [id, label] of Object.entries(voices))
        if (voiceAllowed(id, mode)) picker.add(new Option(label, id))
    picker.value = mode === 'free' && $('engine').value === 'local' ? 'local' : preferredVoice(mode)
    $('voiceAudio').pause()
    $('voiceAudio').hidden = true
    privacy()
}
$('defaultVoice').value = preferredVoice()
all('[data-create]').forEach(btn => btn.onclick = () => selectMode(btn.dataset.create))
function currentEngine() {
    return creation === 'free' ? $('engine').value : 'deepseek'
}
function selectedVoice() {
    const v = $('defaultVoice').value
    return voiceAllowed(v, creation) ? v : preferredVoice(creation)
}
// Reuse only an exact built-in question. A different question on the
// same topic must use actual sources. Never reuse its old movie or cuts.
function starterFor(req) {
    if (req.engine !== 'public' || req.note || !req.topic) return
    const clean = text => text.trim().replace(/[？?。！!\s]+$/u, '')
    for (const key of ['sky','rain','moon','sound','flight']) {
        const lesson = config?.lessons?.[key]
        if (lesson && clean(lesson.topic) === clean(req.topic)) {
            return {kind: key, topic: lesson.topic, scenes: structuredClone(lesson.scenes),
                mode: '内置动画', caveat: '使用映知内置讲稿，未联网检索。'}
        }
    }
}
all('[data-topic]').forEach(btn => btn.onclick = () => {
    $('question').value = config.lessons[btn.dataset.topic].topic
    $('question').focus()
    privacy()
})

function voiceNote(v) {
    if (v === 'original') return '沿用本机原声。修改讲稿后需更换音色。'
    if (v === 'local' || v === 'mute') return '配音在本机处理。'
    if (['stella', 'tide'].includes(v)) return '优先复用本机配音。未缓存的旁白将发送至 DeepSeek，按字符计费。'
    if (v.startsWith('doubao')) return '豆包付费音色。优先复用本机配音。未缓存的旁白将发送至火山引擎豆包语音，按计费字符收费（单条约 ¥0.09–0.17，计入预算上限）；正式合成与试听遇到失败时停止，可选择免费音色或勾选草稿替代。'
    return '优先复用本机配音。未缓存的旁白将发送至微软在线语音服务。'
}

function privacy() {
    const engine = currentEngine(), note = $('note').value.trim()
    const starter = starterFor(requestData())
    const premium = creation === 'premium'
    $('scope').hidden = !!note || engine === 'local' || !!starter
    $('examplesFree').hidden = creation !== 'free' || !!note || engine === 'local'
    $('photoPref').hidden = !config?.version || !!note || engine === 'local' || premium || !!starter
    const missing = missingServices(creation, config?.status)
    $('setupBar').hidden = !missing.length
    $('createActions').hidden = !!missing.length
    if (missing.length) {
        $('missingServices').textContent = creation === 'smart' ? '连接后即可写稿，无需生图或配音密钥。' :
            '还需配置 ' + missing.map(key => providers[key]).join('、')
        $('setupMode').textContent = '连接' + (missing[0] === 'ds' ? ' DeepSeek' : providers[missing[0]])
    }
    let hint
    if (engine === 'deepseek') {
        const n = +$('seconds').value || 60
        const searches = note ? 0 : $('scope').value === 'deep' ? 2 : 1
        const perBatch = config?.status?.model === 'deepseek-v4-pro' ? .4365 : .116
        const estimate = perBatch * Math.ceil(Math.max(3, Math.round(n / 11)) / 14) + searches * .005
        hint = (note ? '将资料发给 DeepSeek。' : '') + '写稿预检约 ¥' + estimate.toFixed(3) + '，实际按量计费。'
        if (premium) hint += '插画约 ¥' + Number(config?.status?.image?.price_yuan ?? .13).toFixed(2) + '/张。'
    } else {
        hint = starter ? '使用内置讲稿和动画，无需检索。' : note || engine === 'local' ?
            '资料在运行映知的电脑上摘录。' : '公开检索只摘录原文。'
    }
    const v = selectedVoice()
    hint += v.startsWith('doubao') ? '豆包配音按量计费。' : voiceNote(v)
    if (!$('photoPref').hidden && $('autoPhotos').checked) hint += ' 用关键词联网配图。'
    $('privacy').textContent = hint
}

function status(state) {
    config.status = state;
    $('linkDot').style.background = state.connected ? '#20ba82' : '#bcc0d1'
    $('model').value = state.model;
    $('keyState').textContent = state.connected ? '已连接 · ' + state.model : '尚未连接，公开检索和内置样片可直接使用。'
    const u = state.usage
    $('usage').textContent = '本次运行用量 · 搜索 ' + (u.search || 0) + ' 次 · 输入 ' + (u.prompt_tokens || 0) + ' / 输出 ' + (u.completion_tokens || 0) + ' tokens · 配音 ' + (u.tts || 0) + ' 计费字符 · 生图 ' + (u.images || 0) + ' 张 · 豆包配音 ' + (u.doubao_tts_chars || 0) + ' 计费字符' +
        (state.budget_yuan ? ' · 估算费用 ¥' + (state.spent_yuan || 0).toFixed(2) + ' / 上限 ¥' + state.budget_yuan.toFixed(2) : ' · 估算费用 ¥' + (state.spent_yuan || 0).toFixed(2) + '，未设上限')
    if (state.budget_yuan !== undefined) $('budget').value = state.budget_yuan
    if (state.image) {
        const im = state.image
        config.images = im.configured
        $('imageProvider').value = im.provider
        $('imageModel').value = im.model || ''
        $('imagePrice').value = im.price_yuan
        $('imageUrlWrap').hidden = im.provider !== 'custom'
        $('imageState').textContent = im.configured ?
            '已配置 · ' + (im.provider === 'seedream' ? '即梦 Seedream' : '自定义生图') + ' · ' + im.model + ' · 约 ¥' + Number(im.price_yuan).toFixed(2) + '/张（估算，计入上方预算）' + (im.source === 'env' ? ' · 来自环境变量' : '') :
            '尚未配置。选服务商、填 API Key 后保存，即可在素材面板生成 AI 插画。'
    }
    if (state.doubao) {
        const db = state.doubao
        $('doubaoPrice').value = db.price_yuan_per_10k
        $('doubaoState').textContent = db.configured ?
            '已配置 · 豆包语音合成 2.0 · 约 ¥' + Number(db.price_yuan_per_10k).toFixed(1) + '/万计费字符（估算，计入上方预算）' + (db.source === 'env' ? ' · 来自环境变量' : '') :
            '尚未配置。开通豆包语音并填 API Key 后保存，即可选用豆包音色；未配置可改选本地或免费音色。'
    }
    for (const key of Object.keys(providers)) {
        const ok = serviceReady(key, state)
        $(key + 'Badge').textContent = ok ? '已配置' : '未连接'
        $(key + 'Badge').classList.toggle('ready', ok)
    }
    $('budgetBadge').textContent = state.budget_yuan ? '上限 ¥' + state.budget_yuan : '未设上限'
    $('paintMissing').hidden = !config.images
    privacy()
}
function showProvider(key) {
    for (const id of Object.keys(providers)) $(id + 'Section').open = id === key
    if (key === 'image' && !config.images && creation === 'premium') {
        $('imageProvider').value = 'seedream'
        $('imageProvider').onchange()
    }
    $('setupTip').textContent = creation === 'free' ? '免费体验无需配置。按需连接一项服务即可使用对应功能。' :
        creationText[creation]
}
async function settings(key) {
    movie.pause()
    status(await api('status'))
    showProvider(key)
    $('config').showModal()
    $('config').scrollTop = 0
}
handle('settings', () => settings())
handle('setupMode', () => settings(missingServices(creation, config.status)[0]))
function nextProvider() {
    if (creation !== 'free') {
        const missing = missingServices(creation, config.status)
        showProvider(missing[0])
        if (!missing.length) $('setupTip').textContent = '准备好了。点击「完成」返回创作。'
    }
}
for (const id of ['forget', 'connect']) handle(id, async () => {
    const clear = id === 'forget';
    $(id).disabled = true
    try {
        status(await api('connect', {
            key: $('key').value,
            model: $('model').value,
            budget_yuan: Number($('budget').value),
            clear
        }));
        if (!clear) nextProvider()
    } catch (e) {
        $('keyState').textContent = e.message
    } finally {
        $('key').value = '';
        $(id).disabled = false
    }
})
handle('saveBudget', async () => {
    status(await api('budget', {
        budget_yuan: Number($('budget').value)
    }));
    notify('预算上限已保存。')
})
$('imageProvider').onchange = () => {
    const p = $('imageProvider').value
    $('imageUrlWrap').hidden = p !== 'custom'
    if (p === 'seedream' && !$('imageModel').value.trim()) $('imageModel').value = 'doubao-seedream-5-5-261028'
}
for (const id of ['saveImage', 'forgetImage']) handle(id, async () => {
    const clear = id === 'forgetImage'
    $(id).disabled = true
    try {
        status(await api('image-config', {
            provider: clear ? 'none' : $('imageProvider').value,
            key: $('imageKey').value,
            model: $('imageModel').value,
            endpoint: $('imageUrl').value,
            price_yuan: Number($('imagePrice').value),
            clear
        }))
        if (!clear) nextProvider()
        notify(clear ? '生图已断开，内存中的密钥已清除。' : '生图设置已保存。')
    } catch (e) {
        $('imageState').textContent = e.message
    } finally {
        $('imageKey').value = ''
        $(id).disabled = false
    }
})
for (const id of ['saveDoubao', 'forgetDoubao']) handle(id, async () => {
    const clear = id === 'forgetDoubao'
    $(id).disabled = true
    try {
        status(await api('doubao-config', {
            key: $('doubaoKey').value,
            price_yuan_per_10k: Number($('doubaoPrice').value),
            clear
        }))
        if (!clear) nextProvider()
        notify(clear ? '豆包语音已断开，内存中的密钥已清除。' : '豆包语音设置已保存。')
    } catch (e) {
        $('doubaoState').textContent = e.message
    } finally {
        $('doubaoKey').value = ''
        $(id).disabled = false
    }
})
$('config').onclose = () => { $('key').value = ''; $('imageKey').value = ''; $('doubaoKey').value = '' }
all('[data-close]').forEach(b => b.onclick = () => b.closest('dialog').close())

function requireDS() {
    if (!config.status.connected) {
        action(() => settings('ds'))()
        throw Error('请在模型设置中连接 DeepSeek。')
    }
}

function show(id) {
    if (!d && ['read', 'desk'].includes(id)) return
    if (busy && id !== 'desk' && id !== 'read') {
        notify('正在处理当前任务，请稍候。');
        return
    }
    if (id === 'library' || id === 'home') drafts.flush()
    movie.pause();
    $('audio').pause()
    all('.page').forEach(el => el.hidden = el.id !== id)
    all('nav button').forEach(el => el.classList.toggle('active', el.dataset.page === (id === 'read' ? 'home' : id)))
    if (id === 'read') {
        drawReading();
        $('chatPlace').append($('chat'))
    }
    if (id === 'desk') {
        $('chatDesk').append($('chat'));
        $('chatDesk').hidden = true;
        editor()
    }
    if (id === 'library') library()
    if (id === 'learn') learn()
    if (d) rememberEditor()
    window.scrollTo(0, 0)
}
all('[data-page],[data-go]').forEach(el => el.onclick = () => {
    if (!busy) show(el.dataset.page || el.dataset.go)
})
handle('logo', () => show('home'));
handle('edit', () => show('desk'));
handle('readagain', () => show('read'))
handle('prefs', () => $('prefPane').hidden = !$('prefPane').hidden)
handle('attach', () => {
    $('inputExtra').hidden = false;
    $('note').focus()
})
handle('clearNote', () => {
    $('inputExtra').hidden = true;
    $('note').value = '';
    $('fileInfo').textContent = '最多 12 MB';
    privacy()
})
handle('pick', () => $('docs').click())
$('docs').onchange = action(async e => {
    const f = e.target.files[0];
    if (!f) return;
    e.target.value = ''
    if (f.size > 12000000) throw Error('文件需小于 12 MB。')
    $('note').value = /\.pdf$/i.test(f.name) ? (await api('pdf', f, true)).text : (await f.text()).slice(0, 30000)
    $('fileInfo').textContent = f.name + ' · ' + $('note').value.length + ' 字';
    privacy()
})
const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
if (!Rec) $('mic').hidden = true
handle('mic', () => {
    const rec = new Rec();
    rec.lang = 'zh-CN';
    rec.onresult = e => {
        $('question').value = e.results[0][0].transcript.slice(0, 120)
        privacy()
    }
    rec.onerror = () => notify('浏览器不支持语音输入或没有录音权限。')
    rec.onend = () => $('mic').style.color = '';
    rec.start();
    $('mic').style.color = 'red'
})
for (const id of ['question', 'note', 'scope', 'seconds', 'defaultVoice', 'autoPhotos']) $(id).oninput = privacy
$('defaultVoice').onchange = () => { rememberVoice(selectedVoice()); privacy() }
$('engine').onchange = () => {
    if ($('engine').value === 'local') {
        $('defaultVoice').value = 'local';
        $('inputExtra').hidden = false
    } else $('defaultVoice').value = preferredVoice()
    privacy()
}
$('question').onkeydown = e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        $('explore').click()
    }
}

function requestData() {
    return {
        topic: $('question').value.trim(),
        note: $('note').value.trim(),
        scope: $('scope').value,
        engine: currentEngine(),
        seconds: +$('seconds').value,
        level: $('level').value,
        duo: selectedVoice() === 'duo'
    }
}

function lock(on) {
    busy = on
    all('#home button,#home select,#home textarea,#home input,#desk input:not([type=range]),#desk select,#desk textarea,#desk button:not(#full,#mute,#play,#cancelRender,#resumeRender),#library button,#learn button,#send,#settings').forEach(el => el.disabled = on)
    $('homeProgress').hidden = !on
    $('undo').disabled = on || !drafts.steps.length
    if (!on)
        for (const n of ['seek', 'mute', 'play']) $(n).disabled = !d?.movie
}

function install(doc, saved = false, index = 0) {
    const project = {
        ...defaults,
        ...structuredClone(doc)
    }
    if (!saved) delete project.id
    if (!drafts.open(project, saved)) return false
    d = project
    if (d.voice === false) d.speaker = 'mute';
    else if (!doc.speaker && doc.kind === 'flight') d.speaker = 'local'
    else if (!doc.speaker) d.speaker = preferredVoice()
    delete d.voice
    at = d.scenes[index] ? index : 0
    d.sources ??= [];
    d.history ??= []
    d.scenes.forEach((s, i) => {
        if (s.shot === undefined && d.kind !== 'notes') s.shot = i
    })
    resetProjectView()
    return true
}

function resetProjectView() {
    $('draftFallback').checked = false
    $('paintProgress').hidden = true
    clearTimeout(previewTimer)
    clearTimeout(cueTimer)
    cueSeq++
    cueList = []
    $('messages').textContent = '';
    $('followup').value = ''
    for (const item of d.history) message(item.q, item.a)
}
async function start(instant) {
    if (busy) return
    const req = requestData()
    if (req.engine === 'local' && !req.note) throw Error('离线模式请添加文字资料。');
    if (!req.topic && !req.note) {
        $('question').focus();
        throw Error('先输入感兴趣的知识点。')
    }
    const missing = missingServices(creation, config.status)
    if (missing.length) return settings(missing[0])
    const speaker = selectedVoice()
    const starter = starterFor(req)
    const premium = creation === 'premium'
    if (req.engine === 'deepseek' && (req.seconds < 15 || req.seconds > 1800)) throw Error('在偏好中选择 15 到 1800 秒。')
    if (!drafts.flush()) return
    lock(true);
    $('homeProgress').lastChild.textContent = starter ? '打开内置动画…' : req.note ? '正在梳理资料…' : '正在检索资料、整理出处…'
    try {
        const data = starter || await api('plan', req)
        data.speaker = speaker
        data.ratio = $('defaultRatio').value
        if (config.version && !starter && !premium) {
            $('homeProgress').lastChild.textContent = '正在按分镜匹配高清照片…'
            const online = !req.note && req.engine !== 'local' && $('autoPhotos').checked
            try {
                const found = await api('photos', {
                    project: data,
                    online
                })
                for (const [i, pics] of Object.entries(found.photos)) data.scenes[i].photos = pics
                if (online && Object.keys(found.photos).length < data.scenes.length) notify('部分镜头未匹配到高清照片，已保留图解。可到「素材」换图。')
            } catch {
                notify('暂时无法配图，已保留讲解和图解。')
            }
        }
        if (!install(data)) return
        drafts.schedule()
        show(instant ? 'desk' : 'read')
    } finally {
        lock(false)
    }
    if (instant) {
        if (premium && !await paintBatch()) return
        await render()
    }
}
handle('explore', () => start(false));
handle('auto', () => start(true))

function release(el) {
    if (el.src?.startsWith('blob:')) URL.revokeObjectURL(el.src)
}
async function still(el, project, index = 0, large = false, cover = false, rawPhoto = false) {
    const token = Symbol();
    el.token = token
    if (!project.scenes[index]?.text?.trim() || !project.scenes[index]?.title?.trim()) return
    try {
        const pic = await api(cover ? 'cover' : 'still', {
            project: {
                ...project,
                sources: [],
                history: []
            },
            index,
            rawPhoto,
            large
        })
        if (token !== el.token || !el.isConnected) return
        release(el);
        el.src = URL.createObjectURL(pic)
    } catch (e) {
        if (large) notify(e.message)
    }
}

function card(doc, tag, caption, saved = false) {
    const el = document.createElement('button');
    el.className = 'card'
    fill(el, '<div class="visual"><img alt=""><span class="corner">' + esc(tag) + '</span><span class="playt">' + (doc.movie ? '▶　' + clock(Math.round(doc.cuts.at(-1))) : doc.scenes.length + ' 镜') + '</span></div><div class="desc"><strong>' + esc(doc.topic) + '</strong><small>' + esc(caption) + '</small></div>')
    el.onclick = () => {
        if (busy || !drafts.flush()) return
        const latest = saved ? get('shelf', []).find(item => item.id === doc.id) : doc
        if (!latest) return library()
        if (!install(latest, saved)) return
        show('desk')
    }
    return el
}

function gallery() {
    const names = group ? (config.featured ? ['moon', 'rain', 'sky', 'sound'] : ['rain', 'sky', 'sound']) : ['hole', 'flight', 'moon']
    if (config.featured && !group) names.splice(0, 3, 'featured', 'hole', 'flight')
    const label = {
        featured: '动物行为',
        hole: '天文学',
        flight: '物理学',
        moon: '地月系统',
        rain: '光学',
        sky: '大气科学',
        sound: '声学'
    }
    const sub = {
        featured: '本机原声 · 15 张实拍 · 随镜配乐',
        hole: '双人对谈 · 随镜配乐',
        flight: '本地女声 · 随镜配乐',
        moon: '月相演示 · 可编辑',
        rain: '水滴光路 · 可编辑',
        sky: '光的散射 · 可编辑',
        sound: '振动与传播 · 可编辑'
    }
    $('examples').replaceChildren()
    for (const k of names) {
        const doc = k === 'featured' ? config.featured : config.lessons[k],
            b = card(doc, label[k], sub[k])
        $('examples').append(b)
        if (k === 'featured') still(b.querySelector('img'), doc)
        else b.querySelector('img').src = '/thumb/' + k + '.jpg'
    }
}
handle('swap', () => {
    group = 1 - group;
    gallery()
})

function drawReading() {
    fill($('answer'), '<small>' + esc(d.mode || '内置讲解') + ' · ' + d.scenes.length + ' 个分镜</small><h2>' + esc(d.topic) + '</h2>' + (d.summary ? '<p class="abstract">' + esc(d.summary) + '</p>' : '') + '<p class="mini">' + esc(d.caveat || '请在发布前核对事实和授权。') + '</p>' + d.scenes.map((s, j) => '<div class="readshot"><b>' + pad(j + 1) + '　' + esc(s.title) + '</b><p>' + esc(s.text) + '</p>' + refLinks(s) + '</div>').join(''))
    const used = new Set(d.scenes.flatMap(s => s.refs || []))
    fill($('citations'), d.sources.map((v, i) => '<div class="src"><small>' + (used.has(i + 1) ? '讲稿引用' : '候选资料') + ' · ' + esc(v.via || '原文') + '</small><br>' + link(v.url, '[' + (i + 1) + '] ' + v.title) + '<details><summary>查看摘录</summary><p>' + esc(v.text) + '</p></details></div>').join('') || '<p class="mini">内置手写分镜，无联网引用。</p>')
}

function refLinks(s) {
    return (s.refs || []).map(n => d.sources[n - 1] ? link(d.sources[n - 1].url, '[' + n + ']') : '').join(' ')
}

// 证据核对：用中文二元组与英文词的重叠，找出与旁白最相关的来源原句。
// 分类只说明文字对应程度，不证明论断为真：
//   low/none 需核对（红色警告）；weak 弱对应请抽查；
//   cross 跨语言无法自动核对；hook 开场提问无事实论断；ok 对应正常。
// 旁白中的数字若在引用来源里找不到，无论重叠多高都保持需核对。
const EVIDENCE_LOW = 0.15
const EVIDENCE_STOP = new Set('的了是在和与或也都就而被把让从到对为有无不这那之其以于及等中上下里个们么呢吧啊'.split(''))

function evidenceGrams(text) {
    const grams = new Set()
    for (const run of String(text ?? '').match(/[一-鿿]+/g) || []) {
        if (run.length === 1) grams.add(run)
        for (let i = 0; i + 1 < run.length; i++) grams.add(run.slice(i, i + 2))
    }
    for (const word of String(text ?? '').toLowerCase().match(/[a-z][a-z0-9]{2,}/g) || [])
        grams.add(word)
    return grams
}

// 一条量值保留符号、量纲和区间。只换算已知单位，未知单位不做猜测。
const SEMANTIC_UNITS = [
    ['毫米', 'len', 1], ['mm', 'len', 1], ['厘米', 'len', 10], ['cm', 'len', 10],
    ['公里', 'len', 1e6], ['千米', 'len', 1e6], ['km', 'len', 1e6], ['米', 'len', 1000],
    ['毫克', 'mass', .001], ['mg', 'mass', .001], ['克', 'mass', 1],
    ['公斤', 'mass', 1000], ['千克', 'mass', 1000], ['kg', 'mass', 1000],
    ['吨', 'mass', 1e6], ['秒', 'time', 1], ['分钟', 'time', 60],
    ['小时', 'time', 3600], ['天', 'time', 86400], ['°C', 'celsius', 1],
    ['℃', 'celsius', 1], ['°F', 'fahrenheit', 1], ['℉', 'fahrenheit', 1],
    ['%', 'ratio', .01], ['‰', 'ratio', .001], ['°', 'angle', 1], ['度', 'angle', 1],
    ['倍', 'factor', 1], ['年', 'year', 1], ['赫兹', 'frequency', 1], ['Hz', 'frequency', 1]
]
const quantityValue = '[+＋−-]?(?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?'
const quantityUnits = SEMANTIC_UNITS.map(x => x[0]).sort((a,b) => b.length - a.length).join('|')
const quantityPattern = new RegExp('(' + quantityValue + ')(?:\\s*[~～到至—–]\\s*(' +
    quantityValue + '))?\\s*(万亿|亿|万)?(' + quantityUnits + ')?', 'g')

function semanticClaims(text) {
    const out = []
    for (const m of String(text ?? '').matchAll(quantityPattern)) {
        const [, dim, scale] = SEMANTIC_UNITS.find(([name]) => name === m[4]) || ['', '', 1]
        const factor = scale * ({万:1e4, 亿:1e8, 万亿:1e12}[m[3]] || 1)
        const numeric = str => Number(str.replace(/[,＋]/g,'').replace('−','-'))
        const value = numeric(m[1])
        if (Number.isFinite(value)) out.push({
            raw: m[0].replace(/\s+/g, ''), value, dim, base: value * factor,
            end: m[2] ? numeric(m[2]) * factor : null, index: m.index
        })
    }
    return out
}

function equalQuantity(a, b) {
    // Only tolerate floating-point roundoff, not a difference in measured values.
    const same = (x,y) => x === y || (x !== null && y !== null &&
        Math.abs(x-y) <= Number.EPSILON * Math.max(Math.abs(x),Math.abs(y)))
    return a.dim === b.dim && same(a.base,b.base) && same(a.end,b.end)
}

function evidenceNumbers(text) {
    return new Set(semanticClaims(text).map(q => String(q.value)))
}

function evidenceLang(text) {
    const zh = (String(text ?? '').match(/[一-鿿]/g) || []).length
    const latin = (String(text ?? '').match(/[A-Za-z]/g) || []).length
    if (zh >= 4 && zh * 4 >= latin) return 'zh'
    if (latin >= 20 && latin > zh * 8) return 'en'
    return 'mixed'
}

function evidenceIsHook(scene) {
    const text = String(scene.text ?? '')
    if (evidenceNumbers(text).size) return false
    // A question that smuggles in a causal/factual assertion is not a hook.
    if (/因为|所以|导致|其实是|正是|就是因为|原因是/.test(text)) return false
    return /^[^。！？!?；;]+[？?]$/.test(text.trim())
}

// 语义校验：文字重叠查不了的错误——单位伪冲突、表述比来源更肯定、
// 无来源因果填充句、以个例代普遍。只标记请人工抽查，不自动改稿。
function semanticFlags(scene, sources, topic = '') {
    const text = String(scene.text ?? '')
    const refs = (scene.refs || []).filter(n => sources?.[n - 1])
    const sourceText = refs.map(n => sources[n - 1].text).join('\n')
    const flags = []
    if (/说法不一|不一致|有争议|不同说法|相差|冲突|各执一词/.test(text)) {
        const claims = semanticClaims(text)
        for (let i = 0; i < claims.length; i++)
            for (let j = i + 1; j < claims.length; j++) {
                const a = claims[i], b = claims[j]
                if (a.dim && a.raw !== b.raw && equalQuantity(a,b))
                    flags.push('疑似单位伪冲突：「' + a.raw + '」与「' + b.raw + '」换算后其实相等')
            }
    }
    const strong = text.match(/必然|一定会|绝对|证明了|证实了|毫无疑问|肯定是/)
    if (strong && sourceText && /可能|或许|研究表明|初步|尚不|有待|倾向于/.test(sourceText) &&
        !sourceText.includes(strong[0]))
        flags.push('表述比来源更肯定（「' + strong[0] + '」），来源只说了可能/研究表明')
    if (sourceText) {
        const sourceGrams = evidenceGrams(sourceText)
        for (const sentence of text.split(/[。！？；]/)) {
            if (sentence.length < 12 || !/因为|所以|导致|原因是|因此|热量/.test(sentence)) continue
            const grams = [...evidenceGrams(sentence)]
                .filter(g => ![...g].every(ch => EVIDENCE_STOP.has(ch)))
            const hits = grams.filter(g => sourceGrams.has(g)).length
            if (grams.length >= 8 && hits / grams.length < 0.08)
                flags.push('因果句在引用来源中找不到对应：「' + sentence.trim().slice(0, 24) + '…」')
        }
    }
    const brands = {}
    for (const m of text.matchAll(/\b[A-Z][a-zA-Z]{2,}\b/g))
        brands[m[0]] = (brands[m[0]] || 0) + 1
    for (const [brand, count] of Object.entries(brands))
        if (count >= 2 && !String(topic).includes(brand) &&
            /手机|所有|普遍|一般|通常|大家|人们/.test(text))
            flags.push('可能以个例代普遍：本镜多次提到 ' + brand + '，但以普遍口吻陈述')
    return flags
}

function bestEvidenceSentence(sceneText, sourceText) {
    const grams = evidenceGrams(sceneText)
    const sentences = (String(sourceText ?? '').match(/[^。！？!?；;\n]+[。！？!?；;]?/g) || [])
        .map(s => s.trim()).filter(s => s.length >= 4)
    let best = {
        sentence: sentences[0] || String(sourceText ?? '').trim().slice(0, 200),
        matched: new Set(),
        score: 0
    }
    for (const sentence of sentences) {
        const matched = new Set([...evidenceGrams(sentence)].filter(g => grams.has(g)))
        const score = grams.size ? matched.size / grams.size : 0
        if (matched.size > best.matched.size ||
            (matched.size === best.matched.size && score > best.score))
            best = {
                sentence,
                matched,
                score
            }
    }
    return best
}

function projectSemanticFlags(project) {
    // Summary/caveat pseudo-conflicts and single-case source dominance are
    // project-level problems no single scene owns.
    const flags = []
    for (const field of ['summary', 'caveat']) {
        const text = String(project?.[field] ?? '')
        if (!/说法不一|不一致|有争议|不同说法|相差|冲突/.test(text)) continue
        const claims = semanticClaims(text)
        for (let i = 0; i < claims.length; i++)
            for (let j = i + 1; j < claims.length; j++) {
                const a = claims[i], b = claims[j]
                if (a.dim && a.raw !== b.raw && equalQuantity(a,b))
                    flags.push('疑似单位伪冲突：「' + a.raw + '」与「' + b.raw + '」换算后其实相等')
            }
    }
    const sources = project?.sources || []
    if (sources.length >= 3) {
        const brands = {}
        for (const source of sources)
            for (const brand of new Set(
                String(source.title ?? '').match(/\b[A-Z][a-zA-Z]{2,}\b/g) || []))
                brands[brand] = (brands[brand] || 0) + 1
        for (const [brand, count] of Object.entries(brands))
            if (count >= Math.ceil(sources.length / 2) &&
                !String(project.topic ?? '').includes(brand))
                flags.push('来源以 ' + brand + ' 个例为主（' + count + '/' +
                    sources.length + ' 份），注意不要以个例代普遍')
    }
    return [...new Set(flags)]
}

// Keep separate claims separate even when the rest of a scene matches verbatim.
function checkStatements(text, sources) {
    const flags = []
    const clauses = str => String(str || '').split(/[。！？!?；;，\n]/).map(x=>x.trim()).filter(Boolean)
    const evidence = sources.flatMap(item => clauses(item.source.text))
    const compact = str => str.replace(/[^\da-zA-Z一-鿿]/g, '')
    const sourceSet = new Set(evidence.map(compact))
    const grams = evidenceGrams(sources.map(item => item.source.text).join('\n'))
    const opposites = [['短','长'],['高','低'],['大','小'],['快','慢'],['多','少'],
        ['强','弱'],['升高','降低'],['增加','减少'],['上升','下降']]
    for (const claim of clauses(text)) {
        const key = compact(claim)
        if (key.length < 4 || sourceSet.has(key)) continue
        const reversed = evidence.some(src => {
            const original = compact(src)
            if (key.replace(/自己|本身|不|没/g, '') === original.replace(/自己|本身|不|没/g, '') &&
                key !== original && /不|没/.test(key + original)) return true
            return opposites.some(([a,b]) => [a,b].some((end,i) =>
                original.endsWith(end) && key === original.slice(0,-end.length) + [b,a][i]))
        })
        if (reversed) flags.push('否定或比较方向可能相反：「' + claim.slice(0,36) + '」')
        // A quantity somewhere else in the source does not establish who it belongs to.
        const values = semanticClaims(claim)
        if (values.length === 1 && values[0].index >= 2) {
            const subject = compact(claim.slice(0, values[0].index))
            const matches = evidence.filter(src => compact(src).startsWith(subject))
                .flatMap(src => semanticClaims(src))
            if (matches.length && !matches.some(q => equalQuantity(values[0],q)))
                flags.push('请核对「' + subject.slice(0,20) + '」的数值，来源为 ' +
                    matches[0].raw + '，旁白为 ' + values[0].raw)
        }
    }
    const sentences = String(text).match(/[^。！？!?；;\n]+[。！？!?；;]?/g) || []
    for (const sentence of sentences) {
        if (sentences.length < 2 || /[？?]$/.test(sentence)) continue
        const words = [...evidenceGrams(sentence)].filter(g =>
            g.length > 1 && ![...g].every(c => EVIDENCE_STOP.has(c)))
        if (words.length >= 4 && words.filter(w => grams.has(w)).length <= words.length * .25)
            flags.push('单句缺少直接对应：「' + sentence.trim().slice(0,36) + '」')
    }
    return [...new Set(flags)]
}

function sceneEvidence(scene, sources, topic = '') {
    const flags = semanticFlags(scene, sources, topic)
    const refs = (scene.refs || []).filter(n => sources?.[n - 1])
    const numbers = evidenceNumbers(scene.text)
    if (evidenceIsHook(scene)) return {
        state: 'hook',
        score: 0,
        items: refs.map(n => ({
            n,
            source: sources[n - 1],
            ...bestEvidenceSentence(scene.text, sources[n - 1].text),
            cross: evidenceLang(scene.text) !== 'mixed' &&
                evidenceLang(sources[n - 1].text) !== 'mixed' &&
                evidenceLang(scene.text) !== evidenceLang(sources[n - 1].text)
        })),
        missingNumbers: [],
        flags
    }
    if (!refs.length) return {
        state: 'none',
        score: 0,
        items: [],
        missingNumbers: [...numbers],
        flags
    }
    const sceneLang = evidenceLang(scene.text)
    const items = refs.map(n => {
        const sourceLang = evidenceLang(sources[n - 1].text)
        return {
            n,
            source: sources[n - 1],
            ...bestEvidenceSentence(scene.text, sources[n - 1].text),
            cross: sceneLang !== 'mixed' && sourceLang !== 'mixed' && sceneLang !== sourceLang
        }
    })
    const sourceNumbers = items.flatMap(item => semanticClaims(item.source.text))
    const missing = semanticClaims(scene.text).filter(q => !sourceNumbers.some(src => equalQuantity(src,q)))
    const missingNumbers = [...new Set(missing.map(q => String(q.value)))]
    const sameLang = items.filter(item => !item.cross)
    const score = sameLang.length ? Math.max(...sameLang.map(item => item.score)) : 0
    if (!sameLang.length) return {
        state: 'cross',
        score,
        items,
        missingNumbers,
        flags
    }
    const issues = checkStatements(scene.text, sameLang)
    flags.push(...issues)
    if (missing.length) flags.push('量值或单位需核对：' + missing.map(q => q.raw).join('、'))
    if (missingNumbers.length || issues.length) return {
        state: 'low',
        score,
        items,
        missingNumbers,
        flags
    }
    if (score >= EVIDENCE_LOW) return {
        state: flags.length ? 'weak' : 'ok',
        score,
        items,
        missingNumbers,
        flags
    }
    // 改写句降级：数字全部有据，且实词（去停用字二元组）在来源中有一定命中。
    const grams = evidenceGrams(scene.text)
    const sourceGrams = new Set(sameLang.flatMap(item => [...evidenceGrams(item.source.text)]))
    const hits = [...grams].filter(g =>
        sourceGrams.has(g) && ![...g].every(ch => EVIDENCE_STOP.has(ch))).length
    return {
        state: hits >= 3 && score >= 0.05 ? 'weak' : 'low',
        score,
        items,
        missingNumbers,
        hits,
        flags
    }
}

function highlightEvidence(sentence, matched) {
    let html = ''
    for (let i = 0; i < sentence.length;) {
        const pair = sentence.slice(i, i + 2)
        const word = /^[A-Za-z][A-Za-z0-9]{2,}/.exec(sentence.slice(i))?.[0]
        if (pair.length === 2 && matched.has(pair)) {
            html += '<mark>' + esc(pair) + '</mark>';
            i += 2
        } else if (word && matched.has(word.toLowerCase())) {
            html += '<mark>' + esc(word) + '</mark>';
            i += word.length
        } else {
            html += esc(sentence[i]);
            i++
        }
    }
    return html
}

function drawEvidence() {
    if (!d) return
    const checks = d.scenes.map(s => sceneEvidence(s, d.sources, d.topic))
    const count = state => checks.filter(c => c.state === state).length
    const risky = count('low') + count('none')
    const parts = ['共 ' + d.scenes.length + ' 镜']
    if (risky) parts.push(risky + ' 镜需核对')
    if (count('weak')) parts.push(count('weak') + ' 镜弱对应请抽查')
    const flagCount = checks.reduce((n, c) => n + (c.flags?.length || 0), 0) +
        projectSemanticFlags(d).length
    if (flagCount) parts.push(flagCount + ' 处语义提示')
    if (count('cross')) parts.push(count('cross') + ' 镜无法自动核对')
    $('evidenceSummary').textContent = !d.sources?.length ?
        '无联网引用，旁白需自行核实' :
        parts.length > 1 ? parts.join('，') :
        '共 ' + d.scenes.length + ' 镜，均有引用且与原文有对应（仍请抽查）'
    if ($('evidence').hidden) return
    const scene = d.scenes[at],
        check = checks[at]
    const head = '<p class="mini">第 ' + pad(at + 1) + ' 镜 · ' + esc(scene.title) +
        (scene.edited ? ' · 旁白已手动修改，请重新核实出处' : '') + '</p>'
    const banner = {
        hook: '<p class="evidence-note">开场提问，无事实论断，不计入需核对。</p>',
        cross: '<p class="evidence-note">引用来源与旁白语言不同，无法自动比对重叠，不计入需核对；请对照下方原文人工确认。' +
            (check.missingNumbers?.length ? '旁白数字 ' + check.missingNumbers.join('、') + ' 未在来源中找到，请重点核对。' : '') + '</p>',
        weak: '<p class="evidence-note">部分文字有对应，仍需抽查改写、语气和条件。</p>',
        low: check.flags?.length ? '' : '<p class="evidence-warn">' + (check.missingNumbers?.length ?
            '旁白数字 ' + check.missingNumbers.join('、') + ' 未在引用来源中找到，请人工核对这一镜的论断。' :
            '与来源原文重叠很低，可能无直接依据，请人工核对这一镜的论断。') + '</p>',
        ok: ''
    }[check.state] || ''
    const flagBanner = check.flags?.length ?
        '<p class="evidence-warn">语义校验提示：' + check.flags.map(esc).join('；') + '。请人工确认。</p>' : ''
    if (check.state === 'none') {
        fill($('evidence'), head + '<p class="evidence-warn">这一镜没有引用来源，论断无出处可核对。发布前请补充来源或删除未经核实的内容。</p>')
        return
    }
    fill($('evidence'), head + banner + flagBanner + check.items.map(item =>
        '<div class="src"><small>[' + item.n + '] ' + esc(item.source.via || '原文') +
        (item.cross ? ' · 跨语言来源，无法自动比对' :
            ' · 与旁白重叠 ' + Math.round(item.score * 100) + '%') + '</small><br>' +
        link(item.source.url, item.source.title || '未命名来源') +
        '<p class="evidence-quote">' + highlightEvidence(item.sentence, item.matched) + '</p>' +
        '</div>').join(''))
}
handle('evidenceToggle', () => {
    const panel = $('evidence')
    panel.hidden = !panel.hidden
    $('evidenceToggle').setAttribute('aria-expanded', String(!panel.hidden))
    drawEvidence()
})

function message(q, a) {
    let el = document.createElement('div');
    el.className = 'bubble';
    fill(el, '<b>' + esc(q) + '</b><p>' + esc(a) + '</p>');
    $('messages').append(el);
    $('messages').scrollTop = $('messages').scrollHeight
}
handle('ask', () => {
    movie.pause();
    $('chatDesk').hidden = false;
    $('followup').placeholder = '关于「' + d.scenes[at].title + '」…';
    $('followup').focus()
})
async function assist(task, question = '') {
    requireDS()
    return api('assist', {
        task,
        question,
        project: d,
        index: at,
        history: d.history
    })
}
handle('send', async () => {
    let q = $('followup').value.trim();
    if (!q) return;
    const current = d
    $('send').disabled = true
    try {
        const a = await assist('ask', q)
        if (current !== d) return
        const text = a.answer + (a.refs || []).map(n => ' [' + n + ']').join('')
        message(q, text);
        drafts.edit(at)
        d.history.push({
            q,
            a: text
        });
        $('followup').value = ''
    } finally {
        $('send').disabled = false
    }
})


function chooseTab(name) {
    all('[data-tab]').forEach(b => {
        b.classList.toggle('on', b.dataset.tab === name);
        $(b.dataset.tab).hidden = b.dataset.tab !== name
    })
}
all('[data-tab]').forEach(b => b.onclick = () => chooseTab(b.dataset.tab))

function syncOptions() {
    $('scorePanel').hidden = !config.version || !d.music
    $('mixLevel').textContent = d.musicLevel + '%'
    refreshCues()
    $('roleLabel').hidden = d.speaker !== 'duo'
    $('translation').hidden = $('translate').hidden = !d.bilingual && d.speaker !== 'english'
    $('voiceTip').textContent = voiceNote(d.speaker)
    $('draftOption').hidden = !d.speaker.startsWith('doubao')
    const warnings = d.movie && Array.isArray(d.voiceWarnings) ? d.voiceWarnings : []
    $('voiceWarnings').hidden = !warnings.length
    $('voiceWarnings').textContent = warnings.length ? '草稿使用晓晓替代豆包 · ' +
        warnings.map(w => '第' + w.scene + '镜第' + w.part + '段').join('、') +
        '。正式发布前请取消草稿选项并重新生成。' : ''
    $('format').textContent = d.ratio + ' · ' + (d.width === 1280 ? '720p' : '1080p')
    $('player').querySelector('.stage').classList.toggle('portrait', d.ratio !== '16:9')
    const text = d.scenes.map(s => s.text).join('')
    const secs = Math.round(text.length / 4.4 / d.speed + d.scenes.reduce((sum, s) => sum + (s.hold || 0) + .6, 0))
    const tts = ['stella', 'tide'].includes(d.speaker) ? ' · 全部重新配音约 ¥' + (text.replace(/[一-鿿]/g, 'xx').length * .0003).toFixed(2) : d.speaker.startsWith('doubao') ? ' · 全部重新配音约 ¥' + (text.replace(/[一-鿿]/g, 'xx').length * (config.status?.doubao?.price_yuan_per_10k ?? 3) / 10000).toFixed(2) + '（豆包估算，缓存命中不付费）' : ''
    $('estimate').textContent = (d.movie ? '已合成 ' + clock(Math.round(d.cuts.at(-1))) : '约 ' + clock(secs)) + ' · ' + text.length + ' 字' + tts
}

function editor() {
    $('speaker').querySelector('[value="original"]')?.remove()
    if (d.speaker === 'original' || d.scenes.some(s => s.recording)) $('speaker').add(new Option('海星 · 本地原声', 'original'))
    $('name').value = d.topic
    for (const id of opts) {
        let el = $(id);
        if (el.type === 'checkbox') el.checked = d[id];
        else el.value = d[id]
    }
    $('keyword').value = d.sources[0]?.english || d.topic
    $('clipList').replaceChildren();
    $('audio').hidden = true
    syncOptions();
    output();
    frames()
}

function output() {
    movie.pause();
    movie.hidden = true
    $('badge').hidden = !!d.movie
    if (d.movie) {
        movie.src = '/media/' + d.movie + '.mp4'
        $('total').textContent = clock(Math.round(d.cuts.at(-1)));
        $('seek').max = d.cuts.at(-1)
    } else {
        movie.removeAttribute('src');
        movie.load();
        $('total').textContent = '--:--'
    }
    $('seek').value = 0;
    $('now').textContent = '00:00'
    for (const n of ['seek', 'mute', 'play']) $(n).disabled = !d.movie
}

function invalidate(allScenes = false) {
    if (d.movie) {
        delete d.movie;
        delete d.cuts;
        delete d.voiceWarnings;
        delete d.cueReport;
        $('cueInfo').hidden = true
        output()
    }
    $('audio').pause();
    $('audio').hidden = true
    syncOptions()
    clearTimeout(previewTimer)
    const index = at
    previewTimer = setTimeout(() => {
        if (allScenes) frames()
        else {
            updateThumb(index);
            if (index === at) still($('still'), d, at, true)
        }
    }, 320)
}

function updateThumb(i) {
    const b = $('frames').children[i];
    if (!b) return
    b.lastChild.textContent = pad(i + 1) + '  ' + d.scenes[i].title
    still(b.firstChild, d, i)
}

function move(from, to) {
    if (busy || from === to || to < 0 || to >= d.scenes.length) return
    drafts.edit(at)
    d.scenes.splice(to, 0, d.scenes.splice(from, 1)[0]);
    at = to
    invalidate();
    frames()
}

function frames() {
    $('count').textContent = d.scenes.length + ' 镜'
    const frameList = $('frames')
    frameList.querySelectorAll('img').forEach(release);
    frameList.replaceChildren()
    const lazy = new IntersectionObserver(items => {
        for (const item of items)
            if (item.isIntersecting) {
                let b = item.target;
                lazy.unobserve(b)
                if (b.isConnected) updateThumb(+b.dataset.index)
            }
    }, {
        root: frameList,
        rootMargin: '160px'
    })
    d.scenes.forEach((s, i) => {
        const b = document.createElement('button');
        b.className = 'frame';
        b.draggable = true;
        b.dataset.index = i
        fill(b, '<img draggable="false" alt=""><span>' + pad(i + 1) + '  ' + esc(s.title) + '</span>')
        frameList.append(b);
        lazy.observe(b)
        b.onclick = () => {
            movie.pause();
            select(i);
            if (d.movie) {
                movie.currentTime = d.cuts[i] + .5;
                movie.hidden = false
            }
        }
        b.ondragstart = e => {
            dragged = i;
            e.dataTransfer.setData('text/plain', String(i))
        }
        b.ondragover = e => e.preventDefault();
        b.ondrop = e => {
            e.preventDefault();
            if (Number.isInteger(dragged)) move(dragged, i);
            dragged = null
        };
        b.ondragend = () => dragged = null
    })
    select(at)
}

function cueDescription(scene, cue) {
    const mode = {word:'配音词级时间', phrase:'录音分句时间', estimate:'分句内估算', even:'按可见时长估算'}
    const parts = []
    if (['flow','compare'].includes(scene.diagram) && Array.isArray(cue?.steps) && cue.steps.length) {
        const times = cue.steps.map((t,i) => (scene.labels?.[i] || '步骤' + (i+1)) + ' ' + Number(t).toFixed(2) + ' 秒')
        parts.push(mode[cue.mode] + ' · ' + times.join('，'))
    }
    if (cue?.figure && Number.isFinite(cue.number))
        parts.push('数字 ' + cue.figure + ' · ' + cue.number.toFixed(2) + ' 秒（' + mode[cue.number_mode] + '）')
    if (parts.length && scene.cueShift) parts.push('以上时间已计入本镜微调，镜头边缘会自动限幅')
    return parts.length ? '本镜开始后 · ' + parts.join('。') : ''
}

function select(i) {
    at = i
    const s = d.scenes[i]
    $('number').textContent = pad(i + 1)
    $('sceneTitle').value = s.title;
    $('script').value = s.text;
    $('translation').value = s.en || ''
    $('graphLabel').hidden = $('labelsLabel').hidden = d.kind !== 'notes' && s.shot !== 99
    $('diagram').value = s.diagram || 'flow';
    $('labels').value = (s.labels || []).join('，');
    $('cueShiftLabel').hidden = d.kind !== 'notes'
    $('cueShift').value = s.cueShift || 0
    const info = d.movie && d.kind === 'notes' ? cueDescription(s, d.cueReport?.[i]) : ''
    $('cueInfo').textContent = info
    $('cueInfo').hidden = !info
    $('hold').value = s.hold || 0
    $('role').value = s.role || (i % 2 ? 'answer' : 'ask')
    $('sceneSource').innerHTML = s.refs?.length ? '出处 ' + refLinks(s) : '自定义分镜'
    drawEvidence()
    showRoll(s);
    showCue()
    $('audio').pause();
    $('audio').hidden = true
    const box = $('frames')
    Array.from(box.children).forEach((el, j) => el.classList.toggle('on', j === i))
    const b = box.children[i]
    if (b) {
        let dx = b.getBoundingClientRect().x - box.getBoundingClientRect().x
        if (dx < 0 || dx + b.offsetWidth > box.clientWidth) box.scrollLeft += dx - 4
    }
    if (movie.hidden) still($('still'), d, i, true)
}
for (const id of opts) $(id).onchange = () => {
    const el = $(id)
    drafts.edit(at)
    d[id] = el.type === 'checkbox' ? el.checked : ['width', 'speed', 'musicLevel'].includes(id) ? Number(el.value) : el.value
    if (id === 'speaker' && voiceAllowed(d.speaker, creation)) {
        rememberVoice(d.speaker)
        $('defaultVoice').value = d.speaker
        privacy()
    }
    if (id === 'bilingual' && d.bilingual) {
        d.captions = true;
        $('captions').checked = true
    }
    invalidate(true)
}
for (const [id, field] of Object.entries({
        sceneTitle: 'title',
        script: 'text',
        translation: 'en',
        diagram: 'diagram',
        labels: 'labels',
        cueShift: 'cueShift',
        hold: 'hold',
        role: 'role'
    })) {
    $(id).oninput = e => {
        drafts.edit(at, e.target.tagName === 'SELECT' ? null : id + '/' + at)
        let val = e.target.value
        if (id === 'script' && d.scenes[at].refs?.length) {
            d.scenes[at].edited = true;
            d.caveat = '旁白已经手动修改，请重新核实出处。'
        }
        if (id === 'cueShift') {
            const shift = Math.min(1, Math.max(-1, Number(val) || 0))
            if (shift) d.scenes[at].cueShift = shift
            else delete d.scenes[at].cueShift
        } else {
            d.scenes[at][field] = id === 'labels' ? val.split(/[，,]/).filter(Boolean).slice(0, 3) : id === 'hold' ? Math.min(12, Math.max(0, +val)) : val
        }
        if (id === 'script') drawEvidence()
        invalidate()
    }
}
$('cueShift').onchange = () => { $('cueShift').value = d.scenes[at].cueShift || 0 }
$('name').oninput = e => {
    drafts.edit(at, 'name')
    d.topic = e.target.value;
    invalidate(true)
}
handle('prev', () => move(at, at - 1));
handle('next', () => move(at, at + 1))
handle('remove', () => {
    if (d.scenes.length === 1) throw Error('至少保留一镜。');
    if (!confirm('删除当前分镜？')) return;
    drafts.edit(at)
    d.scenes.splice(at, 1);
    at = Math.min(at, d.scenes.length - 1);
    invalidate();
    frames()
})
handle('add', () => {
    if (d.scenes.length >= 180) throw Error('每部作品最多 180 镜。')
    drafts.edit(at)
    d.scenes.splice(++at, 0, {
        title: '新知识点',
        text: '请填入要讲解的内容。',
        shot: 99
    })
    invalidate();
    frames();
    $('script').select()
})
handle('listen', async () => {
    const s = d.scenes[at]
    const speaker = d.speaker === 'duo' ? ($('role').value === 'ask' ? 'warm' : 'young') : d.speaker
    if (speaker === 'mute') throw Error('请先选择音色。')
    let text = speaker === 'english' ? s.en : s.text
    if (!text?.trim()) throw Error('请先补充旁白。')
    const b = $('listen'),
        a = $('audio');
    b.disabled = true
    movie.pause();
    b.lastChild.textContent = '正在合成…'
    try {
        let result = await api('listen', {
            speaker,
            recording: s.recording,
            text,
            speed: d.speed
        })
        if (d.scenes[at] !== s) return
        release(a);
        a.src = URL.createObjectURL(result);
        a.hidden = false;
        await a.play()
    } finally {
        b.lastChild.textContent = '试听当前镜头';
        b.disabled = false
    }
})
handle('voiceTry', async () => {
    const v = selectedVoice()
    if (v.startsWith('doubao') && !config.status.doubao?.configured) return settings('speech')
    if (['stella', 'tide'].includes(v) && !config.status.connected) return settings('ds')
    if (v === 'mute') throw Error('请先选择音色。')
    const b = $('voiceTry'),
        a = $('voiceAudio');
    b.disabled = true
    b.lastChild.textContent = '正在合成…'
    try {
        const result = await api('listen', {
            speaker: v === 'duo' ? 'warm' : v,
            text: '你好，我是映知的配音。为什么彩虹是弯的？因为阳光在雨滴里折射了两次。',
            speed: 1
        })
        release(a);
        a.src = URL.createObjectURL(result);
        a.hidden = false;
        await a.play()
    } finally {
        b.lastChild.textContent = '试听音色';
        b.disabled = false
    }
})
handle('translate', async () => {
    const cur = d;
    $('translate').disabled = true
    try {
        const a = await assist('translate');
        if (d !== cur) return
        drafts.edit(at)
        d.scenes.forEach((s, i) => s.en = a.translations[i]);
        invalidate(true);
        notify('翻译已完成，请核对英文。')
    } finally {
        $('translate').disabled = false
    }
})

function validate() {
    if (!d.topic.trim() || d.scenes.some(s => !s.title.trim() || !s.text.trim())) throw Error('请补全作品名称、分镜标题和旁白。')
}
let currentJob = null,
    pendingJob = null

function showJobNotice(job) {
    pendingJob = job
    const box = $('jobNotice')
    if (!job) {
        box.hidden = true
        return
    }
    box.hidden = false
    box.firstChild.textContent = '《' + (job.topic || '未命名作品') + '》' + job.message + '（' + (job.progress || 0) + '%）'
    $('resumeRender').textContent = job.status === 'running' ? '查看渲染进度' : '继续渲染（复用已完成片段）'
}
// The editor may have switched projects or changed since a job was queued.
// Compare against the server's snapshot, including id, not just the title.
function sameRenderProject(current, snapshot) {
    if (!snapshot?.id || current?.id !== snapshot.id) return false
    const contents = ({movie, cuts, voiceWarnings, cueReport, saved, ...input}) => JSON.stringify(input)
    return contents(current) === contents(snapshot)
}

function finishJob(id, result) {
    const snapshot = result.project
    if (!snapshot) throw Error('任务缺少原始草稿，未覆盖当前作品。')
    const activeMatch = sameRenderProject(d, snapshot)
    const saved = drafts.shelf().find(x => x.id === snapshot.id)
    const conflict = saved && !sameRenderProject(saved, snapshot)
    const complete = project => ({
        ...project, movie: id, cuts: result.cuts, voiceWarnings: result.fallbacks || [],
        cueReport: result.cues || []
    })
    if (!activeMatch || conflict) {
        // Never switch away from the active editor, even if saving fails.
        const copy = complete(snapshot)
        if (conflict || d.id === snapshot.id || !saved) {
            copy.id = crypto.randomUUID()
            copy.topic = uniqueTopic(copy.topic.slice(0, 146) + ' · 渲染版', drafts.shelf().map(x => x.topic))
        }
        const archive = new ProjectDrafts(() => {})
        archive.open(copy)
        if (!archive.save()) throw Error('作品库空间不足，未写入渲染版。请腾出空间后重试。')
        notify('渲染完成，已在作品库保存《' + copy.topic + '》，当前草稿未改动。')
    } else {
        Object.assign(d, complete(d))
        at = 0
        const ok = drafts.save()
        editor()
        if (ok) notify(d.voiceWarnings.length ? '草稿已保存，含晓晓替代配音，请检查提示。' : '成片已保存到作品库，可以播放或导出。')
    }
    showJobNotice(null)
}

async function pollJob(id) {
    while (true) {
        const r = await api('job/' + id)
        if (r.status === 'error') throw Error(r.error || '生成失败，请检查配置和磁盘空间。')
        $('progress').querySelector('progress').value = r.progress || 0;
        $('progress').querySelector('p').textContent = r.message + ' · ' + (r.progress || 0) + '%'
        if (r.status === 'done') {
            finishJob(id, r)
            return
        }
        if (r.status === 'cancelled' || r.status === 'interrupted') {
            showJobNotice(r)
            notify(r.message)
            return
        }
        await new Promise(ok => setTimeout(ok, 650))
    }
}
async function watchJob(id) {
    currentJob = id
    lock(true);
    $('audio').pause();
    movie.pause()
    $('progress').hidden = false;
    $('cancelRender').hidden = false
    $('render').lastChild.textContent = '正在合成…'
    try {
        await pollJob(id)
    } finally {
        currentJob = null
        lock(false);
        $('progress').hidden = true;
        $('render').lastChild.textContent = '生成视频'
    }
}
async function render() {
    if (busy) return
    validate()
    if ((d.bilingual || d.speaker === 'english') && d.scenes.some(s => !s.en?.trim())) throw Error('请先补全英文字幕或点击翻译。')
    showJobNotice(null)
    $('progress').querySelector('progress').value = 0;
    $('progress').querySelector('p').textContent = '准备开始'
    const draftFallback = d.speaker.startsWith('doubao') && $('draftFallback').checked
    if (draftFallback && !confirm('草稿模式下，失败段的文字将发送给微软在线晓晓配音。允许本次任务这样做吗？')) return
    if (!drafts.flush()) return
    $('draftFallback').checked = false
    const j = await api('render', {project: d, draftFallback})
    await watchJob(j.id)
}
handle('render', render)
handle('cancelRender', async () => {
    if (!currentJob) return
    $('cancelRender').hidden = true
    await api('job/' + currentJob + '/cancel', {})
    notify('正在取消渲染，已完成片段会保留。')
})
handle('resumeRender', async () => {
    if (!pendingJob || busy) return
    const job = pendingJob
    if (job.status === 'running') {
        showJobNotice(null)
        await watchJob(job.id)
        return
    }
    const r = await api('job/' + job.id + '/resume', {})
    showJobNotice(null)
    if (r.status === 'done') {
        finishJob(job.id, r)
        return
    }
    await watchJob(job.id)
})
async function checkJobs() {
    try {
        const r = await api('jobs')
        const job = (r.jobs || []).find(j => ['running', 'interrupted', 'cancelled'].includes(j.status))
        if (job) showJobNotice(job)
    } catch {}
}
handle('play', async () => {
    if (!d.movie) return;
    if (movie.paused) {
        movie.hidden = false;
        $('audio').pause();
        await movie.play()
    } else movie.pause()
})
$('still').parentElement.onclick = () => {
    if (d.movie) $('play').click();
    else notify('当前为分镜静帧，合成视频后可播放。')
}
for (const [event, sym, title] of [
        ['play', 'pause', '暂停'],
        ['pause', 'play', '播放']
    ]) movie.addEventListener(event, () => {
    icon($('play').firstChild, sym);
    $('play').setAttribute('aria-label', title)
})
movie.ontimeupdate = () => {
    if (!d?.movie || movie.hidden) return
    const t = movie.currentTime;
    $('seek').value = t;
    $('now').textContent = clock(t)
    const i = Math.max(0, Math.min(d.scenes.length - 1, d.cuts.filter(x => x <= t).length - 1))
    if (i !== at) select(i)
}
$('seek').oninput = e => {
    movie.hidden = false;
    movie.currentTime = +e.target.value
}
handle('mute', () => {
    movie.muted = !movie.muted;
    icon($('mute').firstChild, movie.muted ? 'silent' : 'volume')
})
handle('full', () => document.fullscreenElement ? document.exitFullscreen() : $('player').requestFullscreen())
handle('own', () => $('assetFile').click())

function applyAsset(scene, id, credit) {
    if (!d.scenes.includes(scene)) return
    drafts.edit(d.scenes.indexOf(scene))
    delete scene.photos;
    scene.diagramOnly = !id;
    scene.asset = id;
    scene.credit = credit;
    invalidate(true);
    select(at)
}
$('assetFile').onchange = action(async e => {
    const f = e.target.files[0];
    if (!f) return;
    e.target.value = ''
    if (f.size > 50000000) throw Error('请选择小于 50 MB 的素材。')
    const s = d.scenes[at];
    notify('正在导入素材…')
    applyAsset(s, (await api('asset', f, true)).id);
    notify('素材已应用')
})
handle('resetAsset', () => applyAsset(d.scenes[at], undefined))
handle('findClip', async () => {
    const box = $('clipList');
    box.textContent = '正在检索…'
    try {
        const list = await api('commons', {
            query: $('keyword').value
        })
        box.textContent = list.clips.length ? '' : '未找到合适片段，请更换关键词。'
        for (const x of list.clips) {
            const row = document.createElement('div');
            row.className = 'src'
            fill(row, link(x.url, x.title) + '<br>' + esc(x.license) + ' <button class="soft">使用</button>')
            row.querySelector('button').onclick = action(async e => {
                const s = d.scenes[at],
                    b = e.currentTarget;
                b.disabled = true;
                b.textContent = '导入中'
                try {
                    applyAsset(s, (await api('useClip', {
                        src: x.src
                    })).id, x);
                    notify('已应用视频素材')
                } finally {
                    b.textContent = '使用';
                    b.disabled = false
                }
            })
            box.appendChild(row)
        }
    } catch (e) {
        box.textContent = e.message
    }
})
function unillustrated(scenes) {
    return scenes.filter(s => !s.asset && !s.photos?.length && !s.diagramOnly)
}

// Batch only on an explicit premium export or a manual studio action.
// Preserve completed art on cancel, budget failures and connection loss.
let stoppingPaint = false
handle('stopPaint', () => {
    stoppingPaint = true
    $('stopPaint').disabled = true
    $('paintProgress').textContent = '当前图片生成后停止，已完成的插画将保留。'
})
async function paintBatch() {
    if (busy) return false
    const project = d
    const pending = unillustrated(project.scenes)
    if (!pending.length) {
        notify('每镜都有素材或已指定使用图解。')
        return true
    }
    validate()
    const image = config.status.image
    if (!image?.configured) {
        await settings('image')
        return false
    }
    const provider = image.provider === 'seedream' ? '即梦 Seedream' : '自定义图像服务'
    const price = (pending.length * image.price_yuan).toFixed(2)
    if (!confirm('将 ' + pending.length + ' 镜的标题与旁白发送到' + provider +
        '，每镜一张，共约 ¥' + price + '（缓存命中不收费）。取消将保留讲稿，停止后续生成。继续吗？')) return false
    const progress = $('paintProgress')
    chooseTab('assets')
    progress.hidden = false
    stoppingPaint = false
    lock(true)
    $('stopPaint').hidden = false
    $('stopPaint').disabled = false
    let done = 0
    try {
        for (const scene of pending) {
            if (stoppingPaint || d !== project) break
            progress.textContent = '生成插画 ' + (done + 1) + '/' + pending.length
            const {id} = await api('illustrate', {prompt: scene.title + ' ' + scene.text})
            if (d !== project || !project.scenes.includes(scene)) break
            if (!done) drafts.edit(at)
            scene.asset = id
            delete scene.credit
            done++
            if (done === 1) invalidate()
            if (!drafts.save()) throw Error('请导出项目备份后腾出作品库空间。')
        }
        progress.textContent = (stoppingPaint ? '已停止，已完成 ' : '已完成 ') + done + '/' + pending.length + ' 张插画。'
        return !stoppingPaint && done === pending.length && project === d
    } catch (err) {
        progress.textContent = '已生成 ' + done + '/' + pending.length + ' 张。' + err.message
        throw err
    } finally {
        $('stopPaint').hidden = true
        lock(false)
        if (done && d === project) editor()
    }
}
handle('paintMissing', paintBatch)

handle('paint', async () => {
    if (!config.images) {
        await settings('image')
        throw Error('未配置图像服务。请在「模型设置 → AI 插画（生图）」选择服务商并填入 API Key，或直接导入已有插画。')
    }
    const s = d.scenes[at]
    const price = config.status?.image?.price_yuan
    if (!confirm('将本镜的标题和旁白发给已配置的图像服务' + (price !== undefined ? '，约 ¥' + Number(price).toFixed(2) + '/张（估算，相同提示词命中缓存不重复付费）' : '，按服务商规则计费') + '。继续？')) return
    $('paint').disabled = true
    try {
        applyAsset(s, (await api('illustrate', {
            prompt: s.title + ' ' + s.text
        })).id)
    } finally {
        $('paint').disabled = false
    }
})


handle('save', () => {
    if (drafts.save()) notify('已保存到当前浏览器的作品库。')
})
handle('undo', () => {
    if (busy) return
    const step = drafts.undo()
    if (!step) return
    d = step.project
    at = step.index
    resetProjectView()
    editor()
    rememberEditor()
})
$('desk').addEventListener('focusout', () => drafts.group = null)
$('desk').addEventListener('beforeinput', event => {
    const field = event.target
    if (!event.isComposing && (event.inputType === 'insertFromPaste' ||
        field.selectionStart !== field.selectionEnd)) drafts.group = null
})
document.addEventListener('keydown', event => {
    if ($('desk').hidden || busy || event.isComposing || event.defaultPrevented ||
        !(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey ||
        event.key.toLowerCase() !== 'z' || document.querySelector('dialog[open]')) return
    // Leave native undo available in the search and chat inputs.
    if (['followup', 'photoQuery', 'keyword'].includes(event.target.id)) return
    event.preventDefault()
    $('undo').click()
})

function library() {
    const shelf = $('shelf'),
        saved = get('shelf', [])
    shelf.replaceChildren()
    if (!saved.length) {
        shelf.innerHTML = '<div class="paper">还没有作品。点击工作室里的「保存」，或生成第一支视频。</div>';
        return
    }
    shelf.className = 'cards'
    for (let item of saved) {
        const wrap = document.createElement('div'),
            b = card(item, item.movie ? '成片' : '草稿', item.saved + ' · ' + item.ratio, true)
        b.style.width = '100%';
        wrap.append(b);
        shelf.append(wrap);
        still(b.querySelector('img'), item)
        const remove = document.createElement('button');
        remove.textContent = '移出作品库';
        remove.className = 'muted';
        wrap.append(remove)
        remove.onclick = action(() => {
            if (confirm('从当前浏览器移除这个项目？本机视频文件仍然保留。')) {
                if (d.id === item.id && !drafts.flush()) return
                if (!store('shelf', drafts.shelf().filter(x => x.id !== item.id))) return
                drafts.histories.delete(item.id)
                if (d.id === item.id) install(d)
                library()
            }
        })
    }
}
function uniqueTopic(topic, existing) {
    if (!existing.includes(topic)) return topic
    let name = topic + '（导入）', n = 2
    while (existing.includes(name)) name = topic + '（导入' + n++ + '）'
    return name
}
handle('open', () => $('jsonFile').click())
$('jsonFile').onchange = action(async e => {
    const f = e.target.files[0];
    if (!f) return;
    e.target.value = ''
    if (/\.yingzhi$/i.test(f.name)) {
        const result = await api('package/import', f, true)
        const p = result.project
        if (!Array.isArray(p.scenes) || !p.scenes.length) throw Error('无效的项目包。')
        p.topic = uniqueTopic(p.topic || '导入的作品', drafts.shelf().map(x => x.topic))
        if (install(p)) {
            show('desk')
            notify('项目包已导入：' + result.assets + ' 个素材文件' + (result.tts ? '，含 ' + result.tts + ' 条配音缓存' : '') + (result.pronunciation_added ? '，合并 ' + result.pronunciation_added + ' 条发音词典' : '') + '。'); pronLoad()
        }
        return
    }
    let p = JSON.parse(await f.text())
    if (!Array.isArray(p.scenes) || !p.scenes.length || p.scenes.length > 180 || typeof p.topic !== 'string' || p.scenes.some(s => typeof s.title !== 'string' || typeof s.text !== 'string')) throw Error('无效的项目文件。')
    delete p.movie;
    delete p.cuts;
    delete p.id
    if (p.scenes.some(s => s.asset || s.photos?.some(a => a.id?.length === 32) || s.recording) && confirm('项目引用本机素材。若从其他电脑导入，可以移除素材并使用图解。是否移除？'))
        for (let s of p.scenes) {
            delete s.asset;
            if (s.photos?.some(a => a.id?.length === 32)) delete s.photos
            if (s.recording) {
                delete s.recording;
                if (p.speaker === 'original') p.speaker = 'local'
            }
            delete s.credit
        }
    if (install(p)) show('desk')
})

function projectJSON() {
    return new Blob([JSON.stringify(d, null, 2)], { type: 'application/json' })
}

function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => release({
        src: a.href
    }), 5000)
}

function copyTemplate() {
    let t = d.topic,
        q = d.scenes[0].text
    $('copy').value = ({
        '哔哩哔哩': t + ' | 动画拆解\n' + q + '\n本期要点：' + d.scenes.slice(0, 6).map(s => s.title).join('、'),
        '抖音': t + '\n' + q + '\n#科普 #涨知识',
        '小红书': '今天弄懂了「' + t + '」\n' + d.scenes.slice(0, 5).map((s, i) => pad(i + 1) + ' · ' + s.title).join('\n') + '\n#学习笔记'
    })[$('platform').value]
}

function bibliography() {
    return [...d.sources, ...d.scenes.flatMap(s => [s.credit, ...(s.photos || [])]).filter(Boolean)].map((s, i) => '[' + (i + 1) + '] ' + s.title + '\n' + (s.url || '本地资料') + '\n' + (s.artist ? s.artist + ' · ' : '') + (s.license || '') + (s.via?.startsWith('维基') ? 'Wikipedia 贡献者 · 原文节选及编辑 · CC BY-SA 4.0 https://creativecommons.org/licenses/by-sa/4.0/' : '')).join('\n\n')
}
handle('export', () => {
    validate();
    movie.pause();
    $('audio').pause()
    const el = $('files');
    el.replaceChildren()
    for (const [ext, label] of [
            ['mp4', '下载视频'],
            ['m4a', '播客音频'],
            ['srt', '字幕文件']
        ]) {
        const a = document.createElement('a');
        a.className = 'soft';
        a.textContent = label
        if (d.movie) {
            a.href = '/media/' + d.movie + '.' + ext;
            a.download = d.topic + '.' + ext
        } else a.classList.add('off')
        el.append(a)
    }
    for (const [ext, label, fn] of [
            ['jpg', '当前镜头封面', () => api('cover', {
                project: d,
                index: at
            })],
            ['yingzhi', '项目包（含素材）', () => api('package/export', {
                project: d,
                include_tts: $('packageTts').checked
            })],
            ['json', '可编辑项目', projectJSON],
            ['txt', '讲稿与引用', () => new Blob([d.topic + '\n\n' + d.scenes.map(s => s.title + '\n' + s.text + (s.refs || []).map(n => '[' + n + ']').join('') + '\n' + (s.en || '')).join('\n\n') + '\n\n' + bibliography()])]
        ]) {
        const b = document.createElement('button');
        b.className = 'light';
        b.textContent = label
        b.onclick = async () => {
            try {
                download(d.topic + '.' + ext, await fn())
            } catch (e) {
                b.textContent = '导出失败'
            }
        }
        el.append(b)
    }
    copyTemplate();
    $('downloads').showModal()
})
$('platform').onchange = copyTemplate
handle('write', async () => {
    if (!config.status.connected) {
        $('downloads').close();
        requireDS()
    }
    $('write').disabled = true
    try {
        $('copy').value = (await assist('copy', $('platform').value)).copy
    } catch (e) {
        $('downloads').close();
        notify(e.message)
    } finally {
        $('write').disabled = false
    }
})
handle('copyText', async () => {
    let a = $('copy');
    a.select()
    try {
        await navigator.clipboard.writeText(a.value)
    } catch {
        document.execCommand('copy')
    }
    $('downloads').close();
    notify('已复制发布文案')
})

function promptHome(topic) {
    show('home');
    $('question').value = topic;
    $('clearNote').click();
    $('question').focus()
}

function courseCards() {
    $('lessons').replaceChildren()
    for (const l of get('course', [])) {
        const b = document.createElement('button');
        b.className = 'lesson';
        b.textContent = l.title + ' · ' + l.goal;
        b.onclick = () => promptHome(l.title)
        $('lessons').append(b)
    }
}
handle('course', async () => {
    const q = $('courseName').value.trim()
    if (!q) throw Error('请输入课程主题。')
    $('course').disabled = true
    try {
        const a = await assist('course', q);
        store('course', a.lessons);
        courseCards()
    } finally {
        $('course').disabled = false
    }
})
setInterval(() => {
    if (d && !movie.paused && !movie.ended && !movie.seeking && !document.hidden) store('played', get('played', 0) + 1)
}, 1000)

function learn() {
    const items = get('shelf', [])
    fill($('stats'), [
        ['作品', items.length],
        ['观看时长', clock(get('played', 0))],
        ['收藏分镜', items.reduce((n, s) => n + s.scenes.length, 0)]
    ].map(([k, v]) => '<div class="paper"><b>' + v + '</b>' + k + '</div>').join(''))
    const cards = d.scenes.slice(0, 8)
    let html = '',
        w = 640,
        h = 396
    cards.forEach((s, i) => {
        const a = 2 * Math.PI * i / cards.length,
            x = 320 + 220 * Math.cos(a),
            y = 198 + 151 * Math.sin(a)
        html += '<line x1="320" y1="198" x2="' + x + '" y2="' + y + '" stroke="#c0b8ee" stroke-width="1.8"/><g data-pos="' + i + '" transform="translate(' + x + ' ' + y + ')"><rect x="-84" y="-21" width="168" height="42" rx="17" fill="#eeeaff"/><text text-anchor="middle" y="6" font-size="15" fill="#5347b4">' + esc(s.title.slice(0, 10)) + '</text></g>'
    })
    fill($('map'), '<small>当前作品 · ' + esc(d.topic) + ' · 点击节点查看前八个镜头</small><svg viewBox="0 0 640 396">' + html + '<rect x="232" y="172" width="176" height="52" rx="23" fill="#5848d8"/><text text-anchor="middle" x="320" y="204" fill="white" font-size="16">' + esc(d.topic.slice(0, 10)) + '</text></svg>')
    all('#map g').forEach(el => el.onclick = () => {
        show('desk');
        $('frames').children[+el.dataset.pos].click()
    })
    $('rec').replaceChildren()
    const themes = [
        ['黑洞', '引力波是怎么产生的？'],
        ['月', '为什么会发生月食？'],
        ['飞机', '直升机如何悬停？'],
        ['彩虹', '为什么会有双彩虹？'],
        ['声', '耳机为什么能降噪？'],
        ['天空', '为什么日落偏红？'],
        ['极光', '什么是太阳风？']
    ]
    const interests = [...items.map(x => x.topic), d.topic].join(' ')
    let qs = themes.filter(([k]) => interests.includes(k)).map(p => p[1])
    for (let q of [...new Set([...qs, ...d.scenes.slice(0, 2).map(s => s.title + ' 的科学原理'), '为什么会有潮汐？'])].slice(0, 3)) {
        const b = document.createElement('button');
        b.className = 'lesson';
        b.textContent = q;
        b.onclick = () => promptHome(q);
        $('rec').append(b)
    }
    courseCards()
    const test = Array.isArray(d.quiz) && d.quiz.length ? d.quiz : d.scenes.slice(0, 3).map(s => ({
        q: '如何解释「' + s.title + '」？',
        a: s.text
    }))
    fill($('test'), test.map(s => '<details><summary>' + esc(s.q) + '</summary><p class="mini">' + esc(s.a) + '</p></details>').join('') + '<button class="soft" id="quiz">DeepSeek 出题</button>')
    handle('quiz', async () => {
        const current = d
        const a = await assist('quiz');
        if (current !== d) return
        drafts.edit(at)
        d.quiz = a.quiz;
        learn()
    })
}
let cueList = [],
    cueTimer, cueSeq = 0

function refreshCues() {
    if (!config.version) return
    const seq = ++cueSeq
    clearTimeout(cueTimer)
    cueTimer = setTimeout(async () => {
        try {
            const r = await api('cues', {
                project: d
            })
            if (seq === cueSeq) {
                cueList = r.cues;
                showCue()
            }
        } catch {}
    }, 160)
}

function showCue() {
    if (!config.version) return
    const current = d.scenes[at]
    $('mood').value = current.mood || 'auto'
    $('mood').options[0].textContent = '自动 · ' + (config.moods[cueList[at]] || '按讲解匹配').split(' · ')[0]
    $('cueStrip').replaceChildren()
    d.scenes.forEach((s, i) => {
        const b = document.createElement('button')
        const type = cueList[i] || 'flow'
        b.className = 'cue ' + type + (i === at ? ' active' : '')
        b.title = s.title + ' · ' + (config.moods[type] || '')
        b.setAttribute('aria-label', b.title)
        b.setAttribute('aria-pressed', i === at ? 'true' : 'false')
        b.style.flexGrow = Math.max(12, s.text.length)
        b.onclick = () => {
            if (!busy) $('frames').children[i]?.click()
        }
        $('cueStrip').append(b)
    })
}
$('musicLevel').oninput = e => {
    $('mixLevel').textContent = e.target.value + '%'
}
$('mood').onchange = e => {
    const s = d.scenes[at]
    drafts.edit(at)
    if (e.target.value === 'auto') delete s.mood
    else s.mood = e.target.value
    invalidate()
}
handle('audition', async () => {
    const s = d.scenes[at],
        a = $('audio'),
        b = $('audition')
    if (s.mood === 'quiet' || d.musicLevel === 0) throw Error('当前镜头为静音，请更换配乐或调高音量。')
    b.disabled = true;
    movie.pause();
    a.pause()
    try {
        const result = await api('score', {
            project: d,
            index: at
        })
        if (d.scenes[at] !== s || !d.music) return
        release(a);
        a.src = URL.createObjectURL(result);
        a.hidden = false
        await a.play()
    } finally {
        b.disabled = false
    }
})

function showRoll(s) {
    $('photoQuery').value = s.photoQuery || d.sources[0]?.english || d.topic
    $('fitWrap').hidden = !config.version || !s.asset
    $('fit').checked = !!s.fit
    $('credit').innerHTML = s.credit ? link(s.credit.url, s.credit.title) + ' · ' + esc(s.credit.license) : s.asset ? '正在使用本地素材' : ''
    const roll = $('roll')
    $('photoActions').hidden = true
    for (const f of roll.querySelectorAll('img')) release(f)
    roll.replaceChildren()
    if (!s.photos?.length) return
    $('credit').innerHTML = s.photos.map((p, j) => link(p.url, (p.artist || '照片 ' + (j + 1)) + ' · ' + p.license)).join('<br>')
    for (const [j, pic] of s.photos.entries()) {
        const btn = document.createElement('button'),
            img = document.createElement('img')
        btn.title = '预览 · ' + pic.title
        img.alt = '照片 ' + (j + 1)
        btn.append(img);
        roll.append(btn)
        const single = {
            ...d,
            captions: false,
            scenes: [{
                ...s,
                photos: [pic],
                labels: [s.labels?.[j] || s.title]
            }]
        }
        still(img, single, 0, false, false, true)
        btn.onclick = () => {
            movie.pause()
            movie.hidden = true
            $('photoActions').hidden = false
            $('leadPic').disabled = j === 0
            $('leadPic').onclick = () => {
                if (!j || s !== d.scenes[at]) return
                drafts.edit(at)
                s.photos.unshift(...s.photos.splice(j, 1));
                invalidate(true);
                select(at)
            }
            $('removePic').onclick = () => {
                if (s !== d.scenes[at]) return
                drafts.edit(at)
                s.photos.splice(j, 1)
                if (!s.photos.length) {
                    delete s.photos;
                    s.diagramOnly = true
                }
                invalidate(true);
                select(at)
            }
            all('#roll button').forEach(b => b.classList.toggle('selected', b === btn))
            still($('still'), {
                ...d,
                scenes: [{
                    ...s,
                    photos: [pic],
                    title: s.labels?.[j] || s.title,
                    labels: [],
                    text: s.phrases?.[j]?.[1] || s.text
                }]
            }, 0, true, false, true)
        }
    }
}
$('fit').onchange = () => {
    drafts.edit(at)
    d.scenes[at].fit = $('fit').checked;
    invalidate()
}
async function photoMatch(one) {
    const keyword = one ? $('photoQuery').value.trim() : ''
    if (one && !keyword) throw Error('请输入照片关键词，建议用英文名词。')
    const b = one ? $('findPhoto') : $('autoFill'),
        text = b.textContent,
        doc = d
    lock(true);
    movie.pause();
    b.textContent = '匹配中…'
    try {
        const {
            photos
        } = await api('photos', {
            project: d,
            keyword,
            index: one ? at : null,
            online: true
        })
        if (d !== doc) return
        if (!Object.keys(photos).length) throw Error('没有可补的高清照片，已保留原画面。可在单镜输入英文关键词后点「换图」。')
        drafts.edit(at)
        for (const [i, items] of Object.entries(photos)) {
            const s = d.scenes[i]
            delete s.asset;
            delete s.credit;
            delete s.diagramOnly
            if (one) s.photoQuery = keyword
            s.photos = items
        }
        invalidate(true);
        select(at)
        notify('已为 ' + Object.keys(photos).length + ' 镜匹配照片，点击缩略图查看。')
    } finally {
        lock(false);
        b.textContent = text
    }
}
handle('findPhoto', () => photoMatch(true))
handle('autoFill', () => photoMatch(false))

let pronEntries = []
function pronRender() {
    const list = $('pronList');
    list.replaceChildren();
    $('pronCount').textContent = pronEntries.length ? '· ' + pronEntries.length + ' 条' : '';
    pronEntries.forEach((entry, i) => {
        const row = document.createElement('div');
        row.className = 'pron-row';
        const word = document.createElement('input');
        word.className = 'pron-word';
        word.value = entry.word;
        word.maxLength = 12;
        word.setAttribute('aria-label', '要纠正的词');
        word.oninput = () => entry.word = word.value;
        const reading = document.createElement('input');
        reading.value = entry.reading;
        reading.maxLength = 40;
        reading.setAttribute('aria-label', '读法（同音字或拼音）');
        reading.oninput = () => entry.reading = reading.value;
        const pinyin = document.createElement('small');
        pinyin.className = 'pron-pinyin';
        pinyin.textContent = entry.pinyin || '';
        const trial = document.createElement('button');
        trial.className = 'light';
        trial.textContent = '试听';
        trial.onclick = action(async () => {
            const speaker = ['mute', 'english', 'original', 'duo'].includes(d?.speaker) ? 'local' : (d?.speaker || 'local');
            const result = await api('listen', {
                speaker,
                text: '请听这个词：' + word.value + '。',
                speed: d?.speed || 1
            });
            const a = $('audio');
            release(a);
            a.src = URL.createObjectURL(result);
            a.hidden = false;
            await a.play();
        });
        const del = document.createElement('button');
        del.className = 'light';
        del.textContent = '删除';
        del.setAttribute('aria-label', '删除条目 ' + entry.word);
        del.onclick = () => {
            pronEntries.splice(i, 1);
            pronRender();
        };
        row.append(word, reading, pinyin, trial, del);
        list.append(row);
    });
}
async function pronLoad() {
    try {
        pronEntries = (await api('pronunciation')).entries || [];
        pronRender();
    } catch {
        $('pronBox').hidden = true;
    }
}
handle('pronAdd', () => {
    const word = $('pronWord').value.trim(),
        reading = $('pronReading').value.trim();
    if (!word || !reading) throw Error('请填写词和读法。');
    if (pronEntries.some(e => e.word === word)) throw Error('词典里已有「' + word + '」，可直接改那一条。');
    pronEntries.unshift({ word, reading, pinyin: '' });
    $('pronWord').value = $('pronReading').value = '';
    pronRender();
    notify('已加入列表，点「保存词典」后生效。');
});
handle('pronSave', async () => {
    pronEntries = (await api('pronunciation', { entries: pronEntries })).entries;
    pronRender();
    notify('发音词典已保存，试听和渲染都会按新读法合成。');
});
handle('pronReset', async () => {
    if (!confirm('恢复内置默认词典？你的自定义条目会被替换。')) return;
    pronEntries = (await api('pronunciation/reset', {})).entries;
    pronRender();
    notify('已恢复默认发音词典。');
});

async function boot() {
    config = await api('init');
    status(config.status)
    selectMode('free');
    if (!config.version) {
        document.title = '映知 2.0 · 科普创作工作室'
        defaults.music = false
        $('legacy').hidden = false
        $('photoPanel').hidden = true
    }
    for (const [id, label] of Object.entries(config.moods || {})) $('mood').add(new Option(label, id))
    let last
    try {
        last = JSON.parse(sessionStorage.getItem('yingzhi.editor'))
    } catch {}
    const restored = last?.id && get('shelf', []).find(item => item.id === last.id)
    if (restored) install(restored, true, last.index)
    else install(config.featured || config.lessons.hole)
    if ((restored && last.open) || location.hash === '#studio') show('desk')
    gallery()
    checkJobs()
    pronLoad()
}
boot().catch(e => notify('启动失败 · ' + e.message))
