const $ = id => document.getElementById(id)
const symbols = {
    folder: 'M3 19V5h7l2 3h9v11Z',
    save: 'M4 20V4h12l4 4v12ZM8 20v-7h8v7M8 4v5h7V4',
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
document.querySelectorAll('i').forEach(el => icon(el, el.dataset.icon))
let d, at = 0,
    cuts = [],
    config, importing = false,
    busy = false,
    revision = 0,
    previewTimer, toastTimer, lastNote = null,
    planning = false

function lockStory(flag) {
    document.querySelectorAll('aside button,aside textarea,aside input,aside select,#editor button,#editor textarea,#editor input,#load').forEach(el => el.disabled = flag)
}
const movie = $('movie'),
    options = ['theme', 'speed', 'width', 'voice', 'chime', 'captions']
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
    return url === 'still' ? res.blob() : res.json()
}

function setMode(v) {
    importing = v;
    $('topicPane').hidden = v;
    $('notePane').hidden = !v
    $('quick').classList.toggle('on', !v);
    $('import').classList.toggle('on', v)
    $('mode').textContent = $('ai').checked ? '联网 AI' : '本地模式'
    $('tip').textContent = $('ai').checked ? '将发送输入内容至你配置的 AI 服务。' : v ? '按原文顺序摘取关键句，生成知识卡片。' : '新选题可导入讲解资料，自动提取分镜。'
}

function settings() {
    for (const id of options) {
        const el = $(id);
        d[id] = el.type === 'checkbox' ? el.checked : id === 'theme' ? el.value : Number(el.value)
    }
}

function image(el, i, big = false) {
    const token = Symbol();
    el.token = token
    if (!d.scenes[i].title.trim() || !d.scenes[i].text.trim()) return
    api('still', {
        index: i,
        project: d,
        large: big
    }).then(blob => {
        if (token !== el.token || !el.isConnected) return
        if (el.src) URL.revokeObjectURL(el.src);
        el.src = URL.createObjectURL(blob)
    }).catch(e => notify(e.message))
}

function numbers() {
    $('title').textContent = d.topic
    $('count').textContent = d.scenes.length + ' 镜'
    $('add').hidden = d.kind !== 'notes' || d.scenes.length === 8
    $('remove').hidden = d.kind !== 'notes' || d.scenes.length === 1
}

function frames() {
    numbers()
    const list = $('frames')
    list.querySelectorAll('img').forEach(el => URL.revokeObjectURL(el.src))
    list.replaceChildren()
    d.scenes.forEach((s, i) => {
        const b = document.createElement('button');
        b.className = 'frame'
        b.innerHTML = '<img alt=""><span></span>';
        list.appendChild(b)
        b.lastChild.textContent = pad(i + 1) + '  ' + s.title
        b.onclick = () => {
            movie.pause();
            select(i);
            if (cuts.length) {
                movie.currentTime = cuts[i] + .65;
                movie.hidden = false
            }
        }
        image(b.firstChild, i)
    })
    select(at)
}

function select(i) {
    at = i
    Array.from($('frames').children).forEach((b, j) => b.classList.toggle('on', i === j))
    $('sceneTitle').value = d.scenes[i].title;
    $('number').textContent = pad(i + 1)
    $('script').value = d.scenes[i].text
    const strip = $('frames'),
        b = strip.children[i]
    if (b.offsetLeft - strip.offsetLeft < strip.scrollLeft || b.offsetLeft - strip.offsetLeft + b.offsetWidth > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = b.offsetLeft - strip.offsetLeft - 4
    if (!cuts.length || movie.hidden) image($('still'), i, true)
}

function output(id, times) {
    cuts = times;
    movie.pause();
    movie.hidden = true
    const ok = !!id
    $('badge').hidden = ok
    if (ok) {
        movie.src = '/media/' + id + '.mp4';
        $('seek').max = times.at(-1);
        $('total').textContent = clock(times.at(-1))
    } else {
        movie.removeAttribute('src');
        movie.load();
        $('total').textContent = '--:--'
    }
    $('seek').value = 0;
    $('seek').style.setProperty('--p', '0%');
    $('now').textContent = '00:00'
    for (const ext of ['mp4', 'srt']) {
        const a = $(ext);
        a.setAttribute('aria-disabled', String(!ok))
        if (ok) {
            a.href = '/media/' + id + '.' + ext;
            a.download = d.topic + '.' + ext
        } else a.removeAttribute('href')
    }
    for (const n of ['seek', 'mute', 'play']) $(n).disabled = !ok
    $('instruction').textContent = ok ? '选择画面以编辑旁白' : '生成视频后可播放完整动画'
}

function dirty(all = false) {
    revision++
    if (cuts.length) output(null, [])
    clearTimeout(previewTimer)
    const index = at,
        b = $('frames').children[at]
    b.lastChild.textContent = pad(at + 1) + '  ' + d.scenes[at].title
    previewTimer = setTimeout(() => {
        if (all) frames();
        else {
            image(b.firstChild, index);
            if (index === at) image($('still'), at, true)
        }
    }, 250)
}

function mark() {
    Array.from($('pills').children).forEach((b, i) => b.classList.toggle('on', Object.values(config.topics)[i] === $('topic').value))
}

function install(doc, sample = false) {
    clearTimeout(previewTimer);
    revision++;
    at = 0;
    d = doc;
    settings()
    $('topic').value = d.topic;
    mark();
    output(sample ? 'flight' : null, sample ? config.cuts : []);
    frames()
}

function validate() {
    for (const s of d.scenes)
        if (!s.title.trim() || !s.text.trim()) throw Error('请补全每个分镜的标题和旁白。')
}
async function plan() {
    if (busy || planning) return false
    planning = true;
    lockStory(true);
    $('plan').lastChild.textContent = '生成分镜中…'
    try {
        const note = importing ? $('note').value : ''
        if (importing && !note.trim()) throw Error('请先选择文件或粘贴资料。')
        const doc = await api('plan', {
            topic: importing ? '' : $('topic').value,
            note,
            ai: $('ai').checked
        })
        lastNote = importing ? note : null;
        install(doc);
        notify('分镜已更新，检查旁白后即可生成视频。');
        return true
    } catch (e) {
        notify(e.message);
        return false
    } finally {
        planning = false;
        lockStory(false);
        $('plan').lastChild.textContent = '生成分镜'
    }
}
$('render').onclick = async () => {
    if (busy || planning) return
    try {
        validate()
        if (importing ? lastNote !== $('note').value : $('topic').value.trim() !== d.topic) {
            if (!await plan()) return
        }
        const rev = revision
        busy = true;
        movie.pause();
        $('progress').hidden = false
        lockStory(true)
        $('render').lastChild.textContent = '生成中…'
        const {
            id
        } = await api('render', {
            project: d
        })
        while (true) {
            let r = await api('job/' + id)
            if (r.error) throw Error(r.error)
            $('progress').firstChild.value = r.progress
            $('progress').lastChild.textContent = r.message + ' · ' + r.progress + '%'
            if (r.progress === 100) {
                if (revision === rev) {
                    output(id, r.cuts);
                    select(0);
                    notify('视频已生成，可以播放或下载。')
                }
                break
            }
            await new Promise(ok => setTimeout(ok, 650))
        }
    } catch (e) {
        notify(e.message)
    } finally {
        busy = false;
        $('progress').hidden = true;
        $('render').lastChild.textContent = '生成视频'
        lockStory(false)
    }
}
$('quick').onclick = () => setMode(false);
$('import').onclick = () => setMode(true);
$('ai').onchange = () => setMode(importing)
$('plan').onclick = plan;
$('topic').oninput = mark
$('topic').onkeydown = e => {
    if (!e.isComposing && e.key === 'Enter') {
        e.preventDefault();
        plan()
    }
}
$('sceneTitle').oninput = e => {
    d.scenes[at].title = e.target.value;
    dirty()
}
$('script').oninput = e => {
    d.scenes[at].text = e.target.value;
    dirty()
}
$('add').onclick = () => {
    if (d.scenes.length < 8) {
        d.scenes.splice(++at, 0, {
            title: '新知识点',
            text: '请在这里输入旁白。'
        });
        output(null, []);
        frames();
        $('script').select()
    }
}
$('remove').onclick = () => {
    if (d.scenes.length > 1) {
        d.scenes.splice(at, 1);
        at = Math.max(0, at - 1);
        output(null, []);
        frames()
    }
}
for (const id of options) $(id).onchange = () => {
    settings();
    dirty(true)
}
$('play').onclick = () => {
    if (movie.paused) {
        movie.hidden = false;
        movie.play().catch(() => notify('浏览器无法播放，请尝试下载 MP4。'))
    } else movie.pause()
}
$('still').parentElement.onclick = () => {
    if (cuts.length) $('play').click();
    else notify('当前为分镜预览，点击「生成视频」后可播放。')
}
movie.onplay = () => {
    icon($('play').firstChild, 'pause');
    $('play').setAttribute('aria-label', '暂停视频')
}
movie.onpause = () => {
    icon($('play').firstChild, 'play');
    $('play').setAttribute('aria-label', '播放视频')
}
$('seek').oninput = e => {
    movie.hidden = false;
    movie.currentTime = +e.target.value
}
movie.ontimeupdate = () => {
    if (!cuts.length || movie.hidden) return
    let t = movie.currentTime
    $('seek').value = t;
    $('seek').style.setProperty('--p', 100 * t / cuts.at(-1) + '%');
    $('now').textContent = clock(t)
    let i = Math.max(0, Math.min(d.scenes.length - 1, cuts.filter(x => x <= t).length - 1))
    if (i !== at) select(i)
}
$('mute').onclick = () => {
    movie.muted = !movie.muted;
    icon($('mute').firstChild, movie.muted ? 'silent' : 'volume')
}
$('full').onclick = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else $('player').requestFullscreen()
}
$('help').onclick = () => $('info').showModal();
$('close').onclick = () => $('info').close()
$('upload').onclick = () => $('file').click()
$('file').onchange = async e => {
    const f = e.target.files[0];
    if (!f) return
    try {
        if (f.size > 12000000) throw Error('请选择不超过 12 MB 的文件。')
        const s = /\.pdf$/i.test(f.name) ? (await api('pdf', f, true)).text : await f.text()
        $('note').value = s.slice(0, 30000);
        $('fileInfo').textContent = f.name + ' · 已读取 ' + $('note').value.length + ' 字'
    } catch (err) {
        notify(err.message)
    } finally {
        e.target.value = ''
    }
}
$('save').onclick = () => {
    try {
        validate();
        let a = document.createElement('a');
        a.download = d.topic + '.json';
        a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], {
            type: 'application/json'
        }));
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000)
    } catch (e) {
        notify(e.message)
    }
}
$('load').onclick = () => $('jsonFile').click()
$('jsonFile').onchange = async e => {
    let f = e.target.files[0];
    if (!f) return
    try {
        const p = JSON.parse(await f.text())
        if (typeof p.topic !== 'string' || !Array.isArray(p.scenes) || p.scenes.length > 8 || !p.scenes.length || !(Object.hasOwn(config.topics, p.kind) || p.kind === 'notes') || (p.kind !== 'notes' && p.scenes.length !== 5)) throw Error()
        for (const s of p.scenes)
            if (!s.title.trim() || s.title.length > 24 || !s.text.trim() || s.text.length > 100) throw Error()
        for (const id of options) {
            let el = $(id);
            if (el.type === 'checkbox') el.checked = !!p[id];
            else if ([...el.options].some(o => o.value == p[id])) el.value = p[id]
        }
        lastNote = null;
        setMode(false);
        install(p);
        notify('已恢复项目，可继续编辑。')
    } catch {
        notify('无法打开，请选择由映知保存的项目文件。')
    } finally {
        e.target.value = ''
    }
}
async function start() {
    config = await api('init');
    $('aiRow').hidden = !config.ai
    Object.entries(config.topics).forEach(([k, name], i) => {
        let b = document.createElement('button');
        b.textContent = ['飞机升力', '月相', '彩虹', '声波', '蓝天'][i];
        b.title = name
        b.onclick = () => {
            $('topic').value = name;
            $('ai').checked = false;
            setMode(false);
            mark();
            plan()
        };
        $('pills').append(b)
    })
    install(config.sample, !!config.cuts.length)
}
start().catch(e => notify('启动失败 · ' + e.message))
