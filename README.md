# 映知 · Cinetic Lab

用中文制作 16:9 科普动画，在 Mac 上生成可分享的 MP4、可单独编辑的 SRT 和可恢复的分镜项目。

## 使用

1. 在 Finder 里双击 `启动映知.command`。保持终端窗口打开。也可以切换到项目目录，运行 `./启动映知.command`。请通过启动器访问，直接打开 HTML 无法连接渲染引擎。
2. 播放默认的《飞机为什么能飞起来？》样片，或选择月相、彩虹、声波、蓝天。点击内置选题会替换当前分镜，先保存有用的改动。
3. 自定义内容请点「导入资料」，粘贴讲稿或导入 PDF、TXT、MD，点击「生成分镜」。本地规则按原文顺序分段并选取代表句，最多 6 镜。短文可逐句拆分。支持前 25 页文字版 PDF、UTF-8 文本、最多 12 MB 与 3 万字符。扫描件需要先做文字识别。
4. 点击任一缩略图，修改标题和旁白。导入资料和 AI 分镜还可以增减镜头，最多 8 镜。每镜最多 24 字标题和 100 字旁白。核对科学事实和读音，数字与多音字可改用更易朗读的写法。
5. 选择配色、尺寸、语速、中文配音、画面字幕、提示音。修改后先显示静帧，点击「生成视频」渲染。生成期间保持浏览器页面打开。视频以 24 fps 输出，支持 720p 或 1080p。关闭画面字幕仍可下载 SRT。
6. 使用「导出 MP4」「字幕」下载成品。使用「保存项目」下载分镜和设置 JSON，后续点「打开项目」可继续编辑。JSON 不含原资料、音视频和密钥。本地临时文件在正常关闭服务时清理，刷新页面前请保存。终端按 Control+C 退出。

示例视频位于 [demo/flight.mp4](demo/flight.mp4)，字幕位于 [demo/flight.srt](demo/flight.srt)。

## 新主题与联网写稿

离线可用 5 套专属动画，以及从用户资料生成的动态知识卡片。卡片采用章节编号、动态文字和讲解进度，无法自动绘制全新领域的物理模型。可先把任意 AI 写好的中文讲稿粘贴进「导入资料」。

也可以在终端设置兼容 Chat Completions 的服务。在项目目录执行下列命令，按提示输入自己的密钥，输入时不会回显。

```zsh
read -s 'CINETIC_API_KEY?请输入 API 密钥 '
export CINETIC_API_KEY
export CINETIC_BASE_URL='https://api.openai.com/v1'
export CINETIC_MODEL='gpt-4.1-mini'
./启动映知.command
```

重新启动后勾选「联网 AI 编写分镜」，输入任意主题，或用导入资料写稿。仅勾选并请求写稿时将主题或最多 12000 字的资料发给已配置的服务，可能按服务商规则计费。密钥只在服务端环境变量中读取。不要把敏感资料交给外部服务。点击预设选题自动切回本地模式。

## 安装与开发

已在 Apple Silicon、macOS、Python 3.12 上验证。项目目录里的本地环境可直接使用。分发压缩包不带 Python 运行环境，首次运行需要 uv 或 Python 3.12 以及网络，依赖清单见 requirements.txt。中文绘制使用 macOS 的苹方字体。本地服务器只监听 127.0.0.1，从 8642 开始选择空闲端口。

- `story.py` 管理脚本库、本地摘录和可选 AI 写稿。
- `visual.py` 用 Skia 逐帧绘制图形，内置动画为教学示意，尺寸和运动速度不按实际比例。
- `render.py` 用本地模型合成语音，按实际音频长度安排镜头和字幕，调用 Cinetic Stage 和 FFmpeg 输出 H.264/AAC。
- `app.py` 提供预览、导入和渲染接口，`index.html`、`style.css`、`lab.js` 实现编辑器。
- 在项目目录运行 `.venv/bin/python -m unittest test_lab` 测试基础功能。

## 来源

本项目基于 [Cinetic Studio](https://github.com/Leonxlnx/cinetic/tree/main/skills/cinetic-studio/scripts) 的 stage.py 和 motion.py 改编，使用其中的缓动、逐项出现和逐帧渲染功能。stage.py 已调整 FFmpeg 查找路径和编码速度。保留 [原作者 MIT 许可](core/LICENSE)。没有打包上游宣传片及第三方素材。

[melo](melo) 目录包含 [MeloTTS 中英双语 ONNX 模型](https://huggingface.co/csukuangfj/vits-melo-tts-zh_en) 的量化权重、词典、符号表和数字规则，附 [模型许可](melo/LICENSE)。推理由 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 执行。
