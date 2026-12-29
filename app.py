import streamlit as st
import requests
from bs4 import BeautifulSoup
import jieba
import pandas as pd
from collections import Counter
from importlib.metadata import version as _pkg_version

from pyecharts.charts import Bar, Line, Pie, WordCloud, Scatter, Funnel
from pyecharts import options as opts
from pyecharts.globals import ThemeType

# 放在最前面！宽页面模式
st.set_page_config(layout="wide")

# ---------- 参数（想改随时改这两个数） ----------
TOP_N = 20              # 柱状图 / 折线图 / 散点图 / 词云图：展示前 20 个
TOP_N_COMPACT = 20      # 饼图 / 环形图 / 漏斗图：想改回 10 就把这里改成 10
COMPACT_TYPES = ("饼图", "环形图", "漏斗图")


def show_count(chart_type):
    """这个图型实际画几个词"""
    return TOP_N_COMPACT if chart_type in COMPACT_TYPES else TOP_N


def chart_height(chart_type):
    """项数多了就把画布加高，不然图例和标签会挤在一起"""
    return 520 if show_count(chart_type) <= 12 else 640

HL_COLOR = "#FF4D4F"    # 被点中的词：醒目的红
DIM_COLOR = "#D9D9D9"   # 其余的词：浅灰

# 词云专用固定配色：pyecharts 每调用一次 add() 都会随机给词上色，自己接管颜色才不会次次变
PALETTE = ["#5470C6", "#91CC75", "#73C0DE", "#FAC858", "#EE6666",
           "#3BA272", "#FC8452", "#9A60B4", "#EA7CCC", "#2F4554"]
CLOUD_DIM = "#BFBFBF"   # 词云里未被选中的词：统一压成浅灰，让选中那个红字跳出来

stop_words = {"的", "了", "是", "在", "和", "有", "我", "他", "这", "也", "就",
              "都", "而", "及", "与", "等", "可以", "一个", "我们", "他们", "这个", "那个"}


# ---------- 版本兼容：表格"点击选行"需要 Streamlit >= 1.35 ----------
def _streamlit_version():
    try:
        return tuple(int(x) for x in _pkg_version("streamlit").split(".")[:2])
    except Exception:
        return (0, 0)


HAS_TABLE_SELECT = _streamlit_version() >= (1, 35)


def get_selected_rows(event):
    """从 st.dataframe 的返回值里取出被点中的行号，兼容不同版本"""
    if event is None:
        return []
    try:
        return list(event.selection.rows)          # 1.40 及以后
    except Exception:
        pass
    try:
        return list(event["selection"]["rows"])    # 1.35 ~ 1.39
    except Exception:
        return []


# ---------- 1. 抓取网页文本（加缓存，避免每次点击都重新爬网页） ----------
@st.cache_data(show_spinner=False, ttl=3600)
def fetch_text(url: str):
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    return soup.get_text(strip=True)


# ---------- 2. 分词 + 统计词频 + 过滤低频词 ----------
@st.cache_data(show_spinner=False, ttl=3600)
def count_words(text, min_freq):
    words = jieba.lcut(text)
    valid = []
    for w in words:
        w = w.strip()
        if len(w) > 1 and w not in stop_words:
            valid.append(w)
    cnt = Counter(valid)
    filtered = [(k, v) for k, v in cnt.items() if v >= min_freq]
    filtered.sort(key=lambda x: x[1], reverse=True)
    return filtered


# ---------- 3. 生成 pyecharts 图表（highlight = 被点中的那个词） ----------
def build_chart(chart_type, word_list, highlight=None):
    limit = show_count(chart_type)
    items = word_list[:limit]
    names = [x[0] for x in items]
    vals = [x[1] for x in items]
    if highlight not in names:      # 换图型或改过滤条件后，旧的高亮词可能已经不在了
        highlight = None

    init = opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height=f"{chart_height(chart_type)}px",
                         animation_opts=opts.AnimationOpts(animation_duration=300))

    def item_style(n):
        """选中项亮红，其余项变浅灰半透明"""
        return {"color": HL_COLOR if n == highlight else DIM_COLOR,
                "opacity": 1.0 if n == highlight else 0.55}

    # 类目太多时 ECharts 会自动隔几个藏一个标签，这里强制全部显示并斜着摆
    x_axis_opts = opts.AxisOpts(
        axislabel_opts=opts.LabelOpts(interval=0, rotate=35, font_size=11))

    if chart_type == "柱状图":
        c = (Bar(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频柱状图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis"),
                              xaxis_opts=x_axis_opts))
        if highlight:
            # 直接改 series 的数据项，比用 BarItem 稳（不同版本对 BarItem 的必填参数要求不一致）
            c.options["series"][0]["data"] = [
                {"value": v, "itemStyle": item_style(n)} for n, v in items]

    elif chart_type == "折线图":
        mark_data = []
        if highlight:
            idx = names.index(highlight)
            mark_data = [opts.MarkPointItem(
                coord=[names[idx], vals[idx]], value=vals[idx], symbol_size=55,
                itemstyle_opts=opts.ItemStyleOpts(color=HL_COLOR),
                label_opts=opts.LabelOpts(color=HL_COLOR, font_weight="bold"))]
        c = (Line(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals,
                        itemstyle_opts=opts.ItemStyleOpts(color=HL_COLOR) if highlight else None,
                        markpoint_opts=opts.MarkPointOpts(data=mark_data) if mark_data else None)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频折线图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis"),
                              xaxis_opts=x_axis_opts))

    elif chart_type in ("饼图", "环形图"):
        is_donut = chart_type == "环形图"   # 环形图 = 中间挖空的圆环（甜甜圈），不是玫瑰图
        c = (Pie(init_opts=init)
             # 一定要传 (词, 词频) 元组：pyecharts 的 add() 会把 dict 当成"键值对"去解包，
             # 传 {"name":..., "value":...} 会被解成 name="name"、value="value"（饼图就是这么坏掉的）
             .add("", list(zip(names, vals)),
                  radius=["40%", "66%"] if is_donut else ["0%", "66%"],
                  center=["60%", "55%"])
             .set_global_opts(
                 title_opts=opts.TitleOpts(title=f"词频{chart_type}（前 {limit} 个）"),
                 tooltip_opts=opts.TooltipOpts(trigger="item"),
                 legend_opts=opts.LegendOpts(orient="vertical", pos_left="left",
                                             pos_top="middle", type_="scroll",
                                             item_width=14, item_height=10, item_gap=6))
             .set_series_opts(label_opts=opts.LabelOpts(is_show=False),
                              tooltip_opts=opts.TooltipOpts(formatter="{b}: {c} ({d}%)")))
        if highlight:
            # add 完成后再替换数据项，纯 dict 一定能被序列化
            c.options["series"][0]["data"] = [{
                "name": n, "value": v,
                "selected": n == highlight,
                "itemStyle": item_style(n),
                "label": {"show": n == highlight, "formatter": "{b}\n{c}",
                          "color": HL_COLOR, "fontWeight": "bold"},
            } for n, v in items]
            c.options["series"][0]["selectedMode"] = "single"
            c.options["series"][0]["selectedOffset"] = 16

    elif chart_type == "散点图":
        c = (Scatter(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频散点图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis"),
                              xaxis_opts=x_axis_opts))
        if highlight:
            c.options["series"][0]["data"] = [
                {"value": v, "symbolSize": 18 if n == highlight else 8,
                 "itemStyle": item_style(n)} for n, v in items]

    elif chart_type == "漏斗图":
        c = (Funnel(init_opts=init)
             .add("", list(zip(names, vals)),
                  gap=2,
                  min_size="35%",   # 词频差别太大时，最小的那条也不会缩成一根线
                  label_opts=opts.LabelOpts(position="inside",
                                            font_size=12 if limit <= 12 else 10,
                                            color="#fff"))
             .set_global_opts(title_opts=opts.TitleOpts(title=f"词频漏斗图（前 {limit} 个）"),
                              tooltip_opts=opts.TooltipOpts(trigger="item"),
                              legend_opts=opts.LegendOpts(is_show=False)))
        if highlight:
            c.options["series"][0]["data"] = [
                {"name": n, "value": v, "itemStyle": item_style(n)} for n, v in items]

    elif chart_type == "词云图":
        c = (WordCloud(init_opts=init)
             .add("词频", list(zip(names, vals)))
             .set_global_opts(title_opts=opts.TitleOpts(title="词频词云图")))
        # 不管有没有高亮，颜色都自己接管：
        # 没选中 → 用固定调色板；选中了 → 其余全压成浅灰，只留选中那个红字
        c.options["series"][0]["data"] = [
            {"name": n, "value": v,
             "textStyle": {
                 "color": HL_COLOR if n == highlight
                 else (CLOUD_DIM if highlight else PALETTE[i % len(PALETTE)]),
                 "fontWeight": "bolder" if n == highlight else "normal"}}
            for i, (n, v) in enumerate(items)]
    else:
        c = None
    return c


def chart_html(chart, chart_type):
    """词云里每个词摆在哪，是 ECharts 现场用 Math.random 随机的；把 Math.random 换成
    固定种子的伪随机（xorshift32），每次重绘的布局就完全一样，只有被点中的词变色。

    只替换前 5 万次调用，之后自动还原成系统随机，避免影响 ECharts 的其他逻辑。"""
    html = chart.render_embed()
    if chart_type == "词云图":
        seed_script = (
            "<script>(function(){var s=20261229,n=0,orig=Math.random;"
            "Math.random=function(){"
            "if(n++>50000){Math.random=orig;return orig();}"
            "s^=s<<13;s>>>=0;s^=s>>>17;s^=s<<5;s>>>=0;"
            "return s/4294967296;};})();</script>"
        )
        html = html.replace("<head>", "<head>" + seed_script, 1)
    return html


# ---------- 主页面 ----------
st.title("URL 文本词频可视化工具")
url_input = st.text_input("输入文章 URL：")

# 侧边栏：图型筛选 + 低频过滤
with st.sidebar:
    st.header("配置面板")
    chart_options = ["柱状图", "折线图", "饼图", "环形图", "散点图", "漏斗图", "词云图"]
    selected_chart = st.selectbox("选择图表类型", chart_options)
    min_frequency = st.slider("最低词频（过滤低频词）", min_value=1, max_value=10, value=1)
    st.caption("点左侧表格里的任意词汇 → 右侧图表中对应图形高亮，再点同一行可取消。")

if url_input:
    try:
        with st.spinner("正在抓取网页并统计词频…"):
            raw_text = fetch_text(url_input)
            word_freq = count_words(raw_text, min_frequency)

        top20 = word_freq[:20]

        if not top20:
            st.warning("没有统计到词，试试把「最低词频」调低，或换一个网页。")
        else:
            df = pd.DataFrame([{"词语": k, "词频": v} for k, v in top20])

            # 左边表格，右边图表
            col_left, col_right = st.columns([0.9, 1.6])

            with col_left:
                st.subheader("词频排名前 20 的词汇")
                if HAS_TABLE_SELECT:
                    event = st.dataframe(
                        df, height=500, hide_index=True,
                        on_select="rerun",            # 选中后重新运行，好把结果传给图表
                        selection_mode="single-row",  # 一次只选一行
                        key="word_table",
                    )
                    rows = get_selected_rows(event)
                else:
                    st.dataframe(df, height=500, hide_index=True)
                    rows = []
                    st.caption("当前 Streamlit 版本低于 1.35，表格无法点击选中，请先 pip install -U streamlit")

                # 被点中的词（行号越界或没选中就是 None）
                highlight = df.iloc[rows[0]]["词语"] if rows and rows[0] < len(df) else None
                if highlight:
                    st.success(f"已选中：{highlight}")

            with col_right:
                chart = build_chart(selected_chart, top20, highlight)
                # 饼图 / 环形图 / 漏斗图只画前 N 个，选中的词如果排在后面就提醒一下
                shown_names = [k for k, _ in top20[:show_count(selected_chart)]]
                if highlight and highlight not in shown_names:
                    st.info(f"{selected_chart}只展示前 {show_count(selected_chart)} 个词，「{highlight}」不在其中，换个词频更高的或换图表类型试试。")
                if chart:
                    st.components.v1.html(chart_html(chart, selected_chart),
                                          height=chart_height(selected_chart) + 40,
                                          scrolling=False)
    except Exception as e:
        st.error(f"出错：{e}")
