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

st.set_page_config(layout="wide")

HL_COLOR = "#FF4D4F"    # 被点中的词：醒目的红
DIM_COLOR = "#D9D9D9"   # 其余的词：浅灰

stop_words = {"的", "了", "是", "在", "和", "有", "我", "他", "这", "也", "就",
              "都", "而", "及", "与", "等", "可以", "一个", "我们", "他们", "这个", "那个"}

def _streamlit_version():
    try:
        return tuple(int(x) for x in _pkg_version("streamlit").split(".")[:2])
    except Exception:
        return (0, 0)

HAS_TABLE_SELECT = _streamlit_version() >= (1, 35)

def get_selected_rows(event):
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

@st.cache_data(show_spinner=False, ttl=3600)
def fetch_text(url: str):
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    return soup.get_text(strip=True)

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

def build_chart(chart_type, word_list, highlight=None):
    items = word_list[:20]
    names = [x[0] for x in items]
    vals = [x[1] for x in items]
    if highlight not in names:
        highlight = None

    init = opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="520px",
                         animation_opts=opts.AnimationOpts(animation_duration=300))

    def color_of(n):
        return HL_COLOR if n == highlight else DIM_COLOR

    def style_of(n):
        return opts.ItemStyleOpts(color=color_of(n), opacity=1.0 if n == highlight else 0.65)

    if chart_type == "柱状图":
        y_axis = ([opts.BarItem(value=v, itemstyle_opts=style_of(n)) for n, v in items]
                  if highlight else vals)
        c = (Bar(init_opts=init).add_xaxis(names).add_yaxis("词频", y_axis)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频柱状图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis")))

    elif chart_type == "折线图":
        mark_data = []
        line_style = None
        if highlight:
            idx = names.index(highlight)
            line_style = opts.ItemStyleOpts(color=HL_COLOR)
            mark_data = [opts.MarkPointItem(
                coord=[names[idx], vals[idx]], value=vals[idx], symbol_size=55,
                itemstyle_opts=opts.ItemStyleOpts(color=HL_COLOR),
                label_opts=opts.LabelOpts(color=HL_COLOR, font_weight="bold"))]
        c = (Line(init_opts=init).add_xaxis(names)
             .add_yaxis("词频", vals, itemstyle_opts=line_style,
                        markpoint_opts=opts.MarkPointOpts(data=mark_data) if mark_data else None)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频折线图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis")))

    elif chart_type in ("饼图", "环形图"):
        if highlight:
            data = [{"name": n, "value": v, "selected": n == highlight,
                     "itemStyle": {"color": color_of(n), "opacity": 1.0 if n == highlight else 0.5},
                     "label": {"show": n == highlight, "formatter": "{b}\n{c}",
                               "color": HL_COLOR, "fontWeight": "bold"}}
                    for n, v in items]
        else:
            data = [{"name": n, "value": v} for n, v in items]

        pie = (Pie(init_opts=init)
               .add("", data, rosetype="radius" if chart_type == "环形图" else None)
               .set_global_opts(title_opts=opts.TitleOpts(title=f"词频{chart_type}"),
                                tooltip_opts=opts.TooltipOpts(trigger="item"),
                                legend_opts=opts.LegendOpts(orient="vertical", pos_left="left",
                                                            pos_top="middle", type_="scroll",
                                                            item_width=10, item_height=10))
               .set_series_opts(label_opts=opts.LabelOpts(is_show=False),
                                tooltip_opts=opts.TooltipOpts(formatter="{b}: {c} ({d}%)")))

        if highlight:
            pie.options["series"][0]["selectedMode"] = "single"
            pie.options["series"][0]["selectedOffset"] = 16
        c = pie

    elif chart_type == "散点图":
        y_axis = ([opts.ScatterItem(value=v, itemstyle_opts=style_of(n)) for n, v in items]
                  if highlight else vals)
        c = (Scatter(init_opts=init).add_xaxis(names).add_yaxis("词频", y_axis)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频散点图"),
                              tooltip_opts=opts.TooltipOpts(trigger="axis")))

    elif chart_type == "漏斗图":
        y_axis = ([opts.FunnelItem(name=n, value=v, itemstyle_opts=style_of(n))
                   for n, v in items] if highlight else items)
        c = (Funnel(init_opts=init).add("", y_axis)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频漏斗图"),
                              tooltip_opts=opts.TooltipOpts(trigger="item")))

    elif chart_type == "词云图":
        y_axis = ([opts.WordCloudItem(name=n, value=v,
                                      textstyle_opts=opts.TextStyleOpts(color=color_of(n)))
                   for n, v in items] if highlight else items)
        c = (WordCloud(init_opts=init).add("词频", y_axis)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频词云图")))
    else:
        c = None
    return c


st.title("URL 文本词频可视化工具")
url_input = st.text_input("输入文章 URL：")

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
            col_left, col_right = st.columns([0.9, 1.6])

            with col_left:
                st.subheader("词频排名前 20 的词汇")
                if HAS_TABLE_SELECT:
                    event = st.dataframe(df, height=500, hide_index=True,
                                         on_select="rerun",
                                         selection_mode="single-row",
                                         key="word_table")
                    rows = get_selected_rows(event)
                else:
                    st.dataframe(df, height=500, hide_index=True)
                    rows = []
                    st.caption("当前 Streamlit 版本低于 1.35，表格无法点击选中，请先 pip install -U streamlit")

                highlight = df.iloc[rows[0]]["词语"] if rows and rows[0] < len(df) else None
                if highlight:
                    st.success(f"已选中：{highlight}")

            with col_right:
                chart = build_chart(selected_chart, top20, highlight)
                if chart:
                    st.components.v1.html(chart.render_embed(), height=560, scrolling=False)
    except Exception as e:
        st.error(f"出错：{e}")
