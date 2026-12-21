"""Original illustration and narration for the built-in black-hole short."""


def demo():
    lines = [
        (
            "黑洞怎么会发光？",
            "等等，黑洞连光都能困住。那照片里这一圈亮光，又是从哪儿来的？",
            "If even light cannot escape a black hole, where does the bright ring come from?",
            1,
        ),
        (
            "只进不出的边界",
            "先想象一条看不见的边界，叫事件视界。光一旦越过它，就再也回不到外面了。",
            "Light that crosses the event horizon can never get back out.",
            1,
        ),
        (
            "是谁点亮了黑洞？",
            "也就是说，我们看到的光，是从边界外面发出来的？",
            "So the light we see comes from outside that boundary?",
            2,
        ),
        (
            "炽热的吸积盘",
            "对。掉向黑洞的气体，常常会先绕着它打转，形成一个盘。气体在这个过程中被加热，发出强烈的辐射。",
            "Infalling gas can form a disk. As the gas heats up, it radiates energy.",
            2,
        ),
        (
            "光也会拐弯",
            "可一个扁扁的盘，怎么就像一圈光环呢？",
            "How does a flat disk turn into a ring?",
            1,
        ),
        (
            "从背面绕来的光",
            "黑洞附近的时空弯曲得很厉害。背面发出的光，也能绕到我们眼前。于是，明亮的气体，衬出了中间那片黑影。",
            "Curved spacetime bends light from the far side toward us, framing the dark shadow.",
            1,
        ),
    ]
    return dict(
        kind="hole",
        topic="黑洞为什么有一圈亮光？",
        speaker="duo",
        chime=False,
        style="cinema",
        mode="原创示范",
        sources=[
            dict(
                title="NASA · Anatomy of a Black Hole",
                url="https://science.nasa.gov/universe/black-holes/anatomy/",
                text="事件视界、引力透镜、吸积盘与黑洞阴影的图解。",
            ),
            dict(
                title="NASA · Black Holes",
                url="https://science.nasa.gov/universe/black-holes/",
                text="黑洞的性质，以及研究黑洞的方法。",
            ),
        ],
        scenes=[
            dict(
                title=a,
                text=b,
                en=c,
                refs=[n],
                shot=i,
                role="ask" if not i % 2 else "answer",
            )
            for i, (a, b, c, n) in enumerate(lines)
        ],
        quiz=[
            dict(q="光越过哪条边界后无法返回？", a="事件视界"),
            dict(q="黑洞背面的光为何能被看到？", a="时空弯曲使光线改变方向。"),
        ],
        summary="照片里明亮的环来自黑洞周围的物质。光在弯曲的时空里传播，把远处的景象带到眼前。",
    )
