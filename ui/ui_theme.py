"""原生主题的自定义区域配色；不维护第二套外观选择状态。"""

DARK = {
    "bg":"#08131e", "surface":"#0f202d", "surface2":"#142838", "hover":"#2a3b50",
    "ink":"#f3eddf", "body":"#c8d4d9", "muted":"#a7bbc6", "line":"#3b5161",
    "gold":"#eac58b", "accent-fill":"#eac58b", "on-accent":"#17202a",
    "stage1":"#193840", "stage2":"#102e37", "stage3":"#102630", "stage4":"#0d1c28",
    "avatar":"#263345", "wolf-bg":"#3a2b35", "wolf":"#f2b9c3",
    "god-bg":"#253c43", "god":"#b4dfdf", "positive":"#a5dfc5",
    "thinking-bg":"#453d2e", "thinking":"#f6dba5", "on-bar":"#fffdf7",
}

LIGHT = {
    "bg":"#f5f1e6", "surface":"#fffdf7", "surface2":"#ede9dd", "hover":"#dce6f2",
    "ink":"#142838", "body":"#344d55", "muted":"#4a5b5e", "line":"#c7c4b8",
    "gold":"#76501b", "accent-fill":"#79501e", "on-accent":"#fffdf7",
    "stage1":"#dae6dd", "stage2":"#e2ebe4", "stage3":"#fffdf7", "stage4":"#f3efdf",
    "avatar":"#e0e9f4", "wolf-bg":"#f7e5eb", "wolf":"#8e3048",
    "god-bg":"#dff0ef", "god":"#155e62", "positive":"#155e44",
    "thinking-bg":"#f8e9c9", "thinking":"#6b4514", "on-bar":"#fffdf7",
}


def theme_variables(fallback="light"):
    """自定义区域跟随 stApp 的原生 color-scheme，即时响应菜单切换。

    light-dark() 在浏览器中解析，不依赖 st.context 的下一次 Python rerun。
    老浏览器使用当前原生主题的调色板兜底；不改写原生 CSS 变量或 color-scheme。
    """
    palette = DARK if fallback == "dark" else LIGHT
    fixed = ";".join(f"--{key}:{value}" for key, value in palette.items())
    live = ";".join(f"--{key}:light-dark({LIGHT[key]},{DARK[key]})" for key in LIGHT)
    return (f".stApp{{{fixed}}}" + "@supports(color:light-dark(white,black)){"
            + f".stApp{{{live}}}" + "}")


def contrast_ratio(foreground, background):
    """sRGB 相对亮度；用于测试正文和真实按钮配色，不宣称整个站点已无障碍认证。"""
    def luminance(color):
        channels = [int(color[i:i+2],16)/255 for i in (1,3,5)]
        linear = [x/12.92 if x <= 0.04045 else ((x+0.055)/1.055)**2.4 for x in channels]
        return sum(a*b for a,b in zip(linear, (0.2126,0.7152,0.0722)))
    first, second = sorted([luminance(foreground), luminance(background)])
    return (second+0.05)/(first+0.05)
