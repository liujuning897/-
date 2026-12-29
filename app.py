import streamlit as st
import requests
from bs4 import BeautifulSoup
import jieba
from collections import Counter
from pyecharts.charts import Bar, Line, Pie, WordCloud, Scatter, Funnel
from pyecharts import options as opts
from pyecharts.globals import ThemeType

st.set_page_config(layout="wide")

stop_words = {"的", "了", "是", "在", "和", "有", "我", "他", "这", "也", "就", "都", "而", "及", "与", "等", "可以", "一个", "我们", "他们", "这个", "那个"}

def fetch_text(url: str):
    headers = {"User-Agent": "Mozilla/5.0"}
    resp = requests.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    text = soup.get_text(strip=True)
    return text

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

def build_chart(chart_type, word_list, selected_word=None):
    names = [x[0] for x in word_list[:20]]
    vals = [x[1] for x in word_list[:20]]
    data_pairs = list(zip(names, vals))
    init = opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="520px")

    # 颜色：选中词红色，其余默认
    color_list = []
    for name in names:
        if selected_word and name == selected_word:
            color_list.append("#ff4444")
        else:
            color_list.append("#3388dd")

    if chart_type == "柱状图":
        c = (Bar(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals, itemstyle_opts=opts.ItemStyleOpts(color=color_list))
             .set_global_opts(title_opts=opts.TitleOpts(title="词频柱状图"), tooltip_opts=opts.TooltipOpts(trigger="axis")))
    elif chart_type == "折线图":
        c = (Line(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals, itemstyle_opts=opts.ItemStyleOpts(color=color_list))
             .set_global_opts(title_opts=opts.TitleOpts(title="词频折线图"), tooltip_opts=opts.TooltipOpts(trigger="axis")))
    elif chart_type == "饼图":
        c = (Pie(init_opts=init)
             .add("", data_pairs)
             .set_global_opts(
                 title_opts=opts.TitleOpts(title="词频饼图"),
                 tooltip_opts=opts.TooltipOpts(trigger="item"),
                 legend_opts=opts.LegendOpts(orient="vertical", pos_left="left", pos_top="middle", type_="scroll")
             )
             .set_series_opts(
                 label_opts=opts.LabelOpts(is_show=False),
                 tooltip_opts=opts.TooltipOpts(formatter="{b}: {c} ({d}%)")
             ))
        # 饼图单独设置高亮
        for idx, (name, val) in enumerate(data_pairs):
            if selected_word and name == selected_word:
                c.options["series"][0]["data"][idx]["itemStyle"] = {"color": "#ff4444"}
    elif chart_type == "环形图":
        c = (Pie(init_opts=init)
             .add("", data_pairs)
             .set_global_opts(
                 title_opts=opts.TitleOpts(title="词频环形图"),
                 tooltip_opts=opts.TooltipOpts(trigger="item"),
                 legend_opts=opts.LegendOpts(orient="vertical", pos_left="left", pos_top="middle", type_="scroll")
             )
             .set_series_opts(
                 label_opts=opts.LabelOpts(is_show=False),
                 tooltip_opts=opts.TooltipOpts(formatter="{b}: {c} ({d}%)"),
                 rosetype="radius"
             ))
        for idx, (name, val) in enumerate(data_pairs):
            if selected_word and name == selected_word:
                c.options["series"][0]["data"][idx]["itemStyle"] = {"color": "#ff4444"}
    elif chart_type == "散点图":
        c = (Scatter(init_opts=init)
             .add_xaxis(names)
             .add_yaxis("词频", vals, itemstyle_opts=opts.ItemStyleOpts(color=color_list))
             .set_global_opts(title_opts=opts.TitleOpts(title="词频散点图"), tooltip_opts=opts.TooltipOpts(trigger="axis")))
    elif chart_type == "漏斗图":
        c = (Funnel(init_opts=init)
             .add("", data_pairs)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频漏斗图"), tooltip_opts=opts.TooltipOpts(trigger="item")))
    elif chart_type == "词云图":
        c = (WordCloud(init_opts=init)
             .add("词频", data_pairs)
             .set_global_opts(title_opts=opts.TitleOpts(title="词频词云图")))
    else:
        c = None
    return c

# 主页面
st.title("URL 文本词频可视化工具")
url_input = st.text_input("输入文章 URL：")

with st.sidebar:
    st.header("配置面板")
    chart_options = ["柱状图", "折线图", "饼图", "环形图", "散点图", "漏斗图", "词云图"]
    selected_chart = st.selectbox("选择图表类型", chart_options)
    min_frequency = st.slider("最低词频（过滤低频词）", min_value=1, max_value=10, value=1)

if url_input:
    try:
        raw_text = fetch_text(url_input)
        word_freq = count_words(raw_text, min_frequency)
        top20 = word_freq[:20]
        df_data = [{"词语": k, "词频": v} for k, v in top20]

        col_left, col_right = st.columns([0.9, 1.6])
        with col_left:
            st.subheader("词频排名前 20 的词汇（点击选中）")
            selected_rows = st.dataframe(df_data, height=500, selection_mode="single-row", on_select="rerun")
            selected_word = None
            if selected_rows.selection.get("rows"):
                idx = selected_rows.selection["rows"][0]
                selected_word = df_data[idx]["词语"]
                st.info(f"✅ 选中词汇：{selected_word}")

        with col_right:
            chart = build_chart(selected_chart, top20, selected_word=selected_word)
            if chart:
                html = chart.render_embed()
                st.components.v1.html(html, height=540, scrolling=False)
                chart.render()
    except Exception as e:
        st.error(f"出错：{e}")
