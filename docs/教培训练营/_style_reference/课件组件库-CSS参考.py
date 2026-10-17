# -*- coding: utf-8 -*-
"""第一章《看懂智能体》海报级 PPT 渲染管线：HTML(1920x1080) -> PNG -> pptx 全出血。"""
import asyncio, pathlib
from playwright.async_api import async_playwright

OUT = pathlib.Path(__file__).parent
PNG = OUT.parent / "png"
PNG.mkdir(exist_ok=True)

W, H = 1920, 1080

BASE_CSS = """
* { margin:0; padding:0; box-sizing:border-box; }
body { width:1920px; height:1080px; overflow:hidden;
  font-family:"PingFang SC","Noto Sans SC","Microsoft YaHei",sans-serif; position:relative; }
.deep { background:linear-gradient(135deg,#0b1030 0%,#161b4d 45%,#2b1a6b 100%); color:#fff; }
.light { background:linear-gradient(160deg,#eef2ff 0%,#e4eaff 55%,#f6f8ff 100%); color:#1b2154; }
.blob { position:absolute; border-radius:50%; filter:blur(90px); opacity:.55; }
.deep .b1 { width:640px; height:640px; background:#FF6B35; top:-220px; right:-160px; opacity:.32; }
.deep .b2 { width:720px; height:720px; background:#4F6BFF; bottom:-300px; left:-200px; opacity:.40; }
.light .b1 { width:560px; height:560px; background:#FF6B35; top:-240px; right:-180px; opacity:.18; }
.light .b2 { width:640px; height:640px; background:#2563EB; bottom:-280px; left:-220px; opacity:.14; }
.wrap { position:relative; z-index:2; width:100%; height:100%; padding:72px 96px 150px; display:flex; flex-direction:column; }
.badge { display:inline-flex; align-items:center; gap:12px; padding:12px 30px; border-radius:999px;
  background:linear-gradient(90deg,#FF6B35,#ff8f5e); color:#fff; font-size:30px; font-weight:700;
  letter-spacing:2px; box-shadow:0 10px 30px rgba(255,107,53,.35); width:fit-content; }
.badge.blue { background:linear-gradient(90deg,#2563EB,#4F8BFF); box-shadow:0 10px 30px rgba(37,99,235,.3); }
h1 { font-size:104px; font-weight:800; line-height:1.12; letter-spacing:2px; }
h2 { font-size:82px; font-weight:800; line-height:1.15; letter-spacing:1px; }
.sub { font-size:38px; line-height:1.55; opacity:.86; font-weight:500; }
.foot { position:absolute; left:96px; right:96px; bottom:52px; display:flex; justify-content:space-between;
  align-items:center; font-size:26px; opacity:.68; letter-spacing:1px; }
.card { border-radius:26px; padding:38px 40px; }
.deep .card { background:rgba(255,255,255,.07); border:1.5px solid rgba(255,255,255,.16); }
.light .card { background:rgba(255,255,255,.82); border:1.5px solid rgba(37,99,235,.16);
  box-shadow:0 18px 44px rgba(30,42,120,.10); }
.num { width:74px; height:74px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  font-size:36px; font-weight:800; color:#fff; background:linear-gradient(135deg,#FF6B35,#ff9a63);
  box-shadow:0 12px 28px rgba(255,107,53,.4); flex:none; }
.num.blue { background:linear-gradient(135deg,#2563EB,#5b8cff); box-shadow:0 12px 28px rgba(37,99,235,.35); }
.chip { display:inline-block; padding:10px 24px; border-radius:999px; font-size:28px; font-weight:700; }
.deep .chip { background:rgba(255,255,255,.12); border:1.5px solid rgba(255,255,255,.22); }
.light .chip { background:rgba(37,99,235,.10); color:#1d4ed8; border:1.5px solid rgba(37,99,235,.2); }
.hl { background:linear-gradient(180deg,transparent 58%,rgba(255,107,53,.38) 58%); padding:0 6px; }
.orange { color:#FF7A45; } .deep .orange { color:#FFB088; }
.small { font-size:26px; opacity:.72; line-height:1.6; }
"""

PAGES = []  # (filename, html, notes)

def page(name, body_class, inner, notes):
    PAGES.append((name, f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{BASE_CSS}</style></head>"
                        f"<body class='{body_class}'>"
                        f"<div class='blob b1'></div><div class='blob b2'></div>{inner}</body></html>", notes))

# ---------------- P1 封面 ----------------
page("01-封面", "deep", """
<div class="wrap" style="flex-direction:row; align-items:center; gap:40px;">
  <div style="flex:1.1;">
    <div class="badge" style="margin-bottom:40px;">AI 智能体实战训练营 · 第一章</div>
    <h1 style="font-size:126px; text-shadow:0 24px 70px rgba(79,107,255,.5);">看懂<span style="color:#FFB088;">智能体</span></h1>
    <h1 style="font-size:66px; margin-top:24px; opacity:.92;">模型与智能体，各自到底扮演什么角色</h1>
    <div class="sub" style="margin-top:38px; max-width:900px;">
      今天不装任何东西。先把这门课的底层逻辑看明白——<br>
      谁是大脑，谁是手脚，为什么国内照样能玩得转。
    </div>
    <div style="display:flex; gap:18px; margin-top:48px; flex-wrap:wrap;">
      <div class="chip">从零开始</div><div class="chip">纯实操</div>
      <div class="chip">国产模型开箱即用</div><div class="chip">15 个带走的成品</div>
    </div>
  </div>
  <div style="flex:1; display:flex; justify-content:center; align-items:center;">
    <div style="position:relative; width:620px; height:760px;">
      <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:720px; height:720px; border-radius:50%; border:2px solid rgba(255,255,255,.10);"></div>
      <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:560px; height:560px; border-radius:50%; border:2px dashed rgba(255,255,255,.16);"></div>
      <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:420px; height:420px; border-radius:50%; border:2.5px solid rgba(255,140,90,.35);"></div>
      <div style="position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); width:320px; height:320px; border-radius:50%; background:radial-gradient(circle at 34% 28%, #ffc9a8, #ff7a45 42%, #a83c17 78%); box-shadow:0 0 120px rgba(255,107,53,.6), 0 0 240px rgba(79,107,255,.4); display:flex; align-items:center; justify-content:center; font-size:150px;">🧠</div>
      <div style="position:absolute; width:26px; height:26px; border-radius:50%; background:#FFB088; box-shadow:0 0 24px rgba(255,176,136,.9); left:60px; top:190px;"></div>
      <div style="position:absolute; width:18px; height:18px; border-radius:50%; background:#7ea2ff; box-shadow:0 0 22px rgba(126,162,255,.9); right:52px; top:300px;"></div>
      <div style="position:absolute; width:22px; height:22px; border-radius:50%; background:#fff; opacity:.85; box-shadow:0 0 22px rgba(255,255,255,.8); right:150px; bottom:120px;"></div>
      <div class="chip" style="position:absolute; left:-10px; top:80px;">🖐 手脚</div>
      <div class="chip" style="position:absolute; right:-20px; top:200px;">👀 眼睛</div>
      <div class="chip" style="position:absolute; left:20px; bottom:150px;">📦 记忆</div>
      <div class="chip" style="position:absolute; right:0px; bottom:270px;">🧠 大脑</div>
    </div>
  </div>
</div>
<div class="foot"><span>第一章 · 开班导论</span><span>更新免费 · 助教答疑 · 配套文档</span></div>
""", "开场30秒：欢迎来到训练营。今天不装任何东西、不动手操作，先看懂这门课在玩什么。一句话立目标：这节课结束，你能向任何人讲清楚——模型是什么、智能体是什么、为什么国内照样能玩。")

# ---------------- P2 为什么是现在 ----------------
page("02-为什么是现在", "light", """
<div class="wrap">
  <div class="badge blue">为什么是现在</div>
  <h2 style="margin-top:30px;">三年，AI 换了<span class="orange">三个身份</span></h2>
  <div class="sub" style="margin-top:18px;">从「能聊天」到「能干活」，再到「能指挥」——每换一次身份，会用它的人就涨一次身价。</div>
  <div style="display:flex; gap:36px; margin-top:64px; flex:1; align-items:stretch;">
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:22px; border-top:8px solid #2563EB;">
      <div class="num blue">1</div>
      <div style="font-size:44px; font-weight:800;">会聊天</div>
      <div style="font-size:30px; line-height:1.7; opacity:.78;">你问它答，像一个博学的顾问。<br>答得再好，活还是你干。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:22px; border-top:8px solid #FF6B35;">
      <div class="num">2</div>
      <div style="font-size:44px; font-weight:800;">会干活</div>
      <div style="font-size:30px; line-height:1.7; opacity:.78;">给它任务，它自己拆步骤、动手做；<br>交给你的是成品，不是建议。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:22px; border-top:8px solid #2563EB;">
      <div class="num blue">3</div>
      <div style="font-size:44px; font-weight:800;">会指挥</div>
      <div style="font-size:30px; line-height:1.7; opacity:.78;">你只说目标，它安排一整条流水线。<br>这是这门课要带你站的位置。</div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "用「打字员→会用电脑的人」类比：每一次工具升级，不是淘汰人，是淘汰不会用的人。三个身份对应三个时代，这门课的终点是第三格：会指挥。")

# ---------------- P3 聊天框 vs 智能体 ----------------
page("03-聊天框对比", "deep", """
<div class="wrap">
  <div class="badge">先纠正一个印象</div>
  <h2 style="margin-top:28px;">你对 AI 的印象，可能还停在<span style="color:#FFB088;">聊天框</span></h2>
  <div style="display:flex; gap:44px; margin-top:56px; flex:1;">
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:26px;">
      <div style="font-size:42px; font-weight:800; opacity:.75;">聊天框里的 AI</div>
      <div class="card" style="background:rgba(255,255,255,.05); font-size:31px; line-height:1.75; padding:30px 32px;">
        「你可以按以下 8 步来做 PPT……」<br>
        「建议你先整理数据，再画图表……」<br>
        「这个问题有三种方案，各有优劣……」
      </div>
      <div style="font-size:32px; line-height:1.7; opacity:.82;">
        答得头头是道，<span class="hl" style="color:#fff;">但 8 个步骤还是你亲手做</span>。<br>
        它是顾问，不是员工。
      </div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:26px; border:2px solid rgba(255,107,53,.55); background:rgba(255,107,53,.10);">
      <div style="font-size:42px; font-weight:800; color:#FFB088;">智能体</div>
      <div class="card" style="background:rgba(255,255,255,.07); font-size:31px; line-height:1.75; padding:30px 32px;">
        接到「做一份季度汇报 PPT」的目标后：<br>
        自己读数据 → 拟大纲 → 做页面 → 检查排版<br>
        → 把可编辑的 PPT 文件交到你手上。
      </div>
      <div style="font-size:32px; line-height:1.7; opacity:.9;">
        你提目标，<span class="hl" style="color:#fff;">它交付成品</span>。<br>
        它是能上手干活的「数字员工」。
      </div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "让学员回忆用 AI 的挫败感：答得好但落不了地。左右两栏是本课的分水岭——聊天框给建议，智能体给成品。这门课全程站在右栏。")

# ---------------- P4 分工图 ----------------
page("04-总分工", "light", """
<div class="wrap">
  <div class="badge blue">本章最重要的一张图</div>
  <h2 style="margin-top:26px;">一个分工：<span class="orange">模型是大脑</span>，智能体是整个「人」</h2>
  <div style="display:flex; gap:44px; margin-top:52px; flex:1; align-items:stretch;">
    <div class="card" style="width:640px; display:flex; flex-direction:column; justify-content:center; gap:28px; border-top:10px solid #2563EB;">
      <div style="font-size:52px; font-weight:800;">模型 = 大脑</div>
      <div style="font-size:32px; line-height:1.8; opacity:.8;">
        负责「想」：理解你说的话、<br>想出办法、写出内容。<br>
        没有手和脚，<span class="hl">说得出，做不到</span>。
      </div>
      <div style="display:flex; gap:14px; flex-wrap:wrap;">
        <div class="chip">DeepSeek</div><div class="chip">通义千问</div><div class="chip">Kimi</div>
      </div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:30px; border-top:10px solid #FF6B35;">
      <div style="font-size:52px; font-weight:800;">智能体 = 整个「人」</div>
      <div style="font-size:31px; line-height:1.75; opacity:.8;">大脑只是它的一个器官，它还带着：</div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:22px;">
        <div class="card" style="padding:26px 28px;"><div style="font-size:34px; font-weight:800;">🧠 大脑</div><div class="small" style="margin-top:8px;">思考与决策（模型）</div></div>
        <div class="card" style="padding:26px 28px;"><div style="font-size:34px; font-weight:800;">🖐 手脚</div><div class="small" style="margin-top:8px;">操作文件、软件、网页</div></div>
        <div class="card" style="padding:26px 28px;"><div style="font-size:34px; font-weight:800;">👀 眼睛</div><div class="small" style="margin-top:8px;">读你的文件和屏幕</div></div>
        <div class="card" style="padding:26px 28px;"><div style="font-size:34px; font-weight:800;">📦 记忆</div><div class="small" style="margin-top:8px;">记住你的习惯与资料</div></div>
      </div>
    </div>
  </div>
  <div class="small" style="margin-top:26px;">记住这句话：换模型 = 换大脑；用智能体 = 雇了一个完整的人。</div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "本章核心页，停留讲透。打比方：模型是聪明的大脑，智能体是带着这个大脑去上班的人。右边四个器官后面两页逐一展开。金句让学员记下来：换模型=换大脑，用智能体=雇了个人。")

# ---------------- P5 模型 = 大脑 ----------------
page("05-模型是大脑", "deep", """
<div class="wrap">
  <div class="badge">拆开看 · 第一件</div>
  <h2 style="margin-top:26px;">模型 = 大脑：它到底<span style="color:#FFB088;">怎么「聪明」起来的</span></h2>
  <div style="display:grid; grid-template-columns:1fr 1fr; gap:32px; margin-top:52px; flex:1;">
    <div class="card" style="display:flex; gap:28px; align-items:flex-start;">
      <div class="num blue">1</div>
      <div><div style="font-size:40px; font-weight:800;">参数 · 读过的书</div>
      <div style="font-size:29px; line-height:1.7; opacity:.8; margin-top:12px;">万亿级的「知识点」压缩在一个大脑里。书读得越多越杂，见识越广。</div></div>
    </div>
    <div class="card" style="display:flex; gap:28px; align-items:flex-start;">
      <div class="num">2</div>
      <div><div style="font-size:40px; font-weight:800;">训练 · 上学的过程</div>
      <div style="font-size:29px; line-height:1.7; opacity:.8; margin-top:12px;">一遍遍做题、被纠正、再做题。模型的「学历」，就是这么熬出来的。</div></div>
    </div>
    <div class="card" style="display:flex; gap:28px; align-items:flex-start;">
      <div class="num">3</div>
      <div><div style="font-size:40px; font-weight:800;">推理 · 现场思考</div>
      <div style="font-size:29px; line-height:1.7; opacity:.8; margin-top:12px;">拿到你的问题，一个字一个字往前推。深度思考模式，就是让它多想几步再开口。</div></div>
    </div>
    <div class="card" style="display:flex; gap:28px; align-items:flex-start;">
      <div class="num blue">4</div>
      <div><div style="font-size:40px; font-weight:800;">上下文 · 一次记性</div>
      <div style="font-size:29px; line-height:1.7; opacity:.8; margin-top:12px;">一次对话里能记住的话有上限。聊得太长，前面的细节它就「忘」了。</div></div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "四个概念都用生活类比讲：参数=读过的书，训练=上学，推理=现场想，上下文=一次记性。特别强调上下文上限——它是理解后面『大脑的局限』的钥匙。")

# ---------------- P6 大脑的局限 ----------------
page("06-大脑的局限", "light", """
<div class="wrap">
  <div class="badge blue">拆开看 · 第一件（下）</div>
  <h2 style="margin-top:26px;">光有一颗大脑，<span class="orange">不够</span></h2>
  <div class="sub" style="margin-top:18px;">再聪明的大脑也有四件做不到的事——这四件事，恰好是智能体补上的。</div>
  <div style="display:flex; gap:30px; margin-top:56px; flex:1;">
    <div class="card" style="flex:1; border-top:9px solid #2563EB;">
      <div style="font-size:38px; font-weight:800;">记性有限</div>
      <div style="font-size:28px; line-height:1.75; opacity:.78; margin-top:18px;">一次对话装不下你十年的资料，聊久了前面就忘。</div>
      <div class="chip" style="margin-top:22px;">→ 记忆来补</div>
    </div>
    <div class="card" style="flex:1; border-top:9px solid #FF6B35;">
      <div style="font-size:38px; font-weight:800;">不会动手</div>
      <div style="font-size:28px; line-height:1.75; opacity:.78; margin-top:18px;">不能帮你存文件、发邮件、打开软件，只能「说」。</div>
      <div class="chip" style="margin-top:22px;">→ 手脚来补</div>
    </div>
    <div class="card" style="flex:1; border-top:9px solid #2563EB;">
      <div style="font-size:38px; font-weight:800;">看不到你的现场</div>
      <div style="font-size:28px; line-height:1.75; opacity:.78; margin-top:18px;">你电脑里有什么文件、做到哪一步了，它一无所知。</div>
      <div class="chip" style="margin-top:22px;">→ 眼睛来补</div>
    </div>
    <div class="card" style="flex:1; border-top:9px solid #FF6B35;">
      <div style="font-size:38px; font-weight:800;">会一本正经说错</div>
      <div style="font-size:28px; line-height:1.75; opacity:.78; margin-top:18px;">自信满满的口吻，不代表内容可靠，关键结论要核对。</div>
      <div class="chip" style="margin-top:22px;">→ 自检来补</div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "这四条对应右边四个『补法』，是下一页的引子。特别讲第四条：AI说错话时口吻一样自信，所以课程里反复强调核对关键数字——这也是我们的专业态度。")

# ---------------- P7 智能体四件套 ----------------
page("07-智能体四件套", "deep", """
<div class="wrap">
  <div class="badge">拆开看 · 第二件</div>
  <h2 style="margin-top:26px;">智能体 = 大脑 + <span style="color:#FFB088;">手脚 + 眼睛 + 记忆</span></h2>
  <div class="sub" style="margin-top:18px;">把上一页缺的四块补上，一个「能干活的数字员工」就成型了。</div>
  <div style="display:flex; gap:30px; margin-top:56px; flex:1;">
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:18px; background:rgba(79,107,255,.16); border-color:rgba(120,150,255,.4);">
      <div style="font-size:48px;">🧠</div>
      <div style="font-size:40px; font-weight:800;">大脑 · 模型</div>
      <div style="font-size:28px; line-height:1.75; opacity:.82;">理解目标、想出办法、写出内容。可以整个换掉——这就是「切换模型」。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:18px; background:rgba(255,107,53,.15); border-color:rgba(255,140,90,.4);">
      <div style="font-size:48px;">🖐</div>
      <div style="font-size:40px; font-weight:800;">手脚 · 工具</div>
      <div style="font-size:28px; line-height:1.75; opacity:.82;">读写文件、操作软件、打开网页。任务落地全靠它，干的是真活。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:18px; background:rgba(79,107,255,.16); border-color:rgba(120,150,255,.4);">
      <div style="font-size:48px;">👀</div>
      <div style="font-size:40px; font-weight:800;">眼睛 · 感知</div>
      <div style="font-size:28px; line-height:1.75; opacity:.82;">看懂你的文件、表格、屏幕截图。知道现场情况，才知道下一步做什么。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:18px; background:rgba(255,107,53,.15); border-color:rgba(255,140,90,.4);">
      <div style="font-size:48px;">📦</div>
      <div style="font-size:40px; font-weight:800;">记忆 · 积累</div>
      <div style="font-size:28px; line-height:1.75; opacity:.82;">记住你的偏好、模板、常用资料。越用越懂你，第二个月比第一个月好用。</div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "对照第4页收拢。重点点『大脑可以整个换掉』——为后面切换模型做铺垫。记忆这一条制造期待：这门课教你怎么让它越用越懂你（技能包/知识库两个项目就是干这个的）。")

# ---------------- P8 工作循环 ----------------
page("08-工作循环", "light", """
<div class="wrap">
  <div class="badge blue">拆开看 · 第二件（下）</div>
  <h2 style="margin-top:26px;">智能体干活的<span class="orange">一个完整循环</span></h2>
  <div style="display:flex; gap:48px; margin-top:48px; flex:1;">
    <div style="flex:1.25; display:flex; flex-direction:column; gap:16px; justify-content:center;">
      <div class="card" style="display:flex; align-items:center; gap:26px; padding:20px 30px;">
        <div class="num blue" style="width:60px; height:60px; font-size:28px;">1</div>
        <div><div style="font-size:33px; font-weight:800;">理解任务 <span style="font-size:25px; font-weight:500; opacity:.65;">听懂你的目标，不懂就反问</span></div></div></div>
      <div class="card" style="display:flex; align-items:center; gap:26px; padding:20px 30px;">
        <div class="num" style="width:60px; height:60px; font-size:28px;">2</div>
        <div><div style="font-size:33px; font-weight:800;">规划步骤 <span style="font-size:25px; font-weight:500; opacity:.65;">把大目标拆成可执行的小步骤</span></div></div></div>
      <div class="card" style="display:flex; align-items:center; gap:26px; padding:20px 30px;">
        <div class="num blue" style="width:60px; height:60px; font-size:28px;">3</div>
        <div><div style="font-size:33px; font-weight:800;">动手行动 <span style="font-size:25px; font-weight:500; opacity:.65;">用工具一步步做，产出中间结果</span></div></div></div>
      <div class="card" style="display:flex; align-items:center; gap:26px; padding:20px 30px;">
        <div class="num" style="width:60px; height:60px; font-size:28px;">4</div>
        <div><div style="font-size:33px; font-weight:800;">自检结果 <span style="font-size:25px; font-weight:500; opacity:.65;">对照目标查一遍：做全了吗？做对了吗？</span></div></div></div>
      <div class="card" style="display:flex; align-items:center; gap:26px; padding:20px 30px; border-left:10px solid #FF6B35;">
        <div class="num" style="width:60px; height:60px; font-size:28px;">5</div>
        <div><div style="font-size:33px; font-weight:800;">交付成品 <span style="font-size:25px; font-weight:500; opacity:.65;">不满意就再来一轮，满意才交文件</span></div></div></div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; justify-content:center; gap:26px; background:rgba(37,99,235,.08);">
      <div class="chip blue" style="width:fit-content;">举个例子 · 做一份季度汇报 PPT</div>
      <div style="font-size:31px; line-height:2.0; opacity:.85;">
        <b>理解</b>：汇报对象是老板，重点是增长<br>
        <b>规划</b>：先读数据 → 拟大纲 → 做 12 页 → 查排版<br>
        <b>行动</b>：打开你的表格，算数、写文案、排页面<br>
        <b>自检</b>：数字对不对？有没有超页数？<br>
        <b>交付</b>：一份<span class="hl">可以直接改的 PPT 文件</span>
      </div>
      <div class="small">整个循环你只出现在第一步——提目标。</div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "用右侧PPT例子把五步串起来讲一遍。强调两个点：一是『自检』——好智能体和差智能体的区别就在这一步；二是『交付成品不是建议』——呼应第3页。")

# ---------------- P9 智能体横评 ----------------
page("09-智能体横评", "deep", """
<div class="wrap">
  <div class="badge">市面上的「数字员工」</div>
  <h2 style="margin-top:26px;">各大智能体，<span style="color:#FFB088;">各自强在哪</span></h2>
  <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:24px; margin-top:36px;">
    <div class="card"><div style="font-size:36px; font-weight:800;">Codex</div>
      <div style="font-size:25px; line-height:1.62; opacity:.82; margin-top:12px;">工程干活能力强，上手快，适合从零到一做产品、写程序。</div>
      <div class="chip" style="margin-top:18px;">适合：想做东西出来的人</div></div>
    <div class="card"><div style="font-size:36px; font-weight:800;">Claude Code</div>
      <div style="font-size:25px; line-height:1.62; opacity:.82; margin-top:12px;">长任务、大工程稳，改复杂项目细致，会主动检查自己。</div>
      <div class="chip" style="margin-top:18px;">适合：做大项目的人</div></div>
    <div class="card"><div style="font-size:36px; font-weight:800;">Cursor</div>
      <div style="font-size:25px; line-height:1.62; opacity:.82; margin-top:12px;">带界面的写程序工具，边看边改，对新手最友好。</div>
      <div class="chip" style="margin-top:18px;">适合：想看得见的人</div></div>
    <div class="card"><div style="font-size:36px; font-weight:800;">通义灵码</div>
      <div style="font-size:25px; line-height:1.62; opacity:.82; margin-top:12px;">国产、中文好、国内网络直连，企业内使用省心。</div>
      <div class="chip" style="margin-top:18px;">适合：国内团队</div></div>
    <div class="card"><div style="font-size:36px; font-weight:800;">扣子 / 低代码智能体</div>
      <div style="font-size:25px; line-height:1.62; opacity:.82; margin-top:12px;">不写代码，拖一拖就搭出自己的应用，门槛最低。</div>
      <div class="chip" style="margin-top:18px;">适合：完全零基础</div></div>
    <div class="card" style="background:rgba(255,107,53,.14); border-color:rgba(255,140,90,.45);">
      <div style="font-size:36px; font-weight:800; color:#FFB088;">该怎么选？</div>
      <div style="font-size:27px; line-height:1.7; opacity:.9; margin-top:14px;"><b>工具会变，方法论不变。</b>本课主讲一个，讲透一套「指挥数字员工」的方法，换工具不丢手艺。</div>
    </div>
  </div>
  <div class="small" style="margin-top:20px;">各家能力迭代很快，以官方最新信息为准；实操以官方最新版本为准。</div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "各家优势一句话讲过去，不要陷入参数对比。落点是最后那张橙卡：学员买的是方法论不是工具。工具年年换，会指挥数字员工的手艺不过时。")

# ---------------- P10 模型横评 ----------------
page("10-模型横评", "light", """
<div class="wrap">
  <div class="badge blue">市面的「大脑」</div>
  <h2 style="margin-top:26px;">各家大脑横评：<span class="orange">国内能用的才是好大脑</span></h2>
  <div style="display:flex; gap:36px; margin-top:42px; flex:1;">
    <div style="width:600px; display:flex; flex-direction:column; gap:22px;">
      <div class="chip" style="background:rgba(220,38,38,.14); color:#b91c1c; border-color:rgba(220,38,38,.3); width:fit-content; font-size:30px;">国际大牌 · 国内用不了</div>
      <div class="card" style="flex:1; display:flex; flex-direction:column; justify-content:center; border-left:10px solid #dc2626; opacity:.88;">
        <div style="font-size:38px; font-weight:800;">GPT 系列</div>
        <div style="font-size:27px; line-height:1.7; opacity:.82; margin-top:12px;">综合能力强，行业标杆</div>
      </div>
      <div class="card" style="flex:1; display:flex; flex-direction:column; justify-content:center; border-left:10px solid #dc2626; opacity:.88;">
        <div style="font-size:38px; font-weight:800;">Claude 系列</div>
        <div style="font-size:27px; line-height:1.7; opacity:.82; margin-top:12px;">长内容处理强，细致</div>
      </div>
      <div class="small" style="line-height:1.7;">好是真好，<br>但不在我们的可用清单里。</div>
    </div>
    <div style="flex:1; display:flex; flex-direction:column; gap:22px;">
      <div class="chip" style="background:rgba(22,163,74,.15); color:#15803d; border-color:rgba(22,163,74,.32); width:fit-content; font-size:30px;">国产大脑 · 国内直连 · 课程主战场</div>
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:22px; flex:1;">
        <div class="card" style="border-left:10px solid #FF6B35; display:flex; flex-direction:column; justify-content:center; background:rgba(255,107,53,.08);">
          <div style="display:flex; align-items:center; gap:16px;"><div style="font-size:38px; font-weight:800;">DeepSeek</div><div class="chip" style="background:linear-gradient(90deg,#FF6B35,#ff8f5e); color:#fff; border:none; font-size:24px; padding:8px 20px;">课程主推</div></div>
          <div style="font-size:27px; line-height:1.7; opacity:.85; margin-top:12px;">国产之光：能力强、价格低、可自由切换</div>
        </div>
        <div class="card" style="border-left:10px solid #16a34a; display:flex; flex-direction:column; justify-content:center;">
          <div style="font-size:38px; font-weight:800;">通义千问</div>
          <div style="font-size:27px; line-height:1.7; opacity:.82; margin-top:12px;">生态全、价格亲民，中文稳</div>
        </div>
        <div class="card" style="border-left:10px solid #16a34a; display:flex; flex-direction:column; justify-content:center;">
          <div style="font-size:38px; font-weight:800;">Kimi</div>
          <div style="font-size:27px; line-height:1.7; opacity:.82; margin-top:12px;">读长文档强，适合资料整理</div>
        </div>
        <div class="card" style="border-left:10px solid #16a34a; display:flex; flex-direction:column; justify-content:center;">
          <div style="font-size:38px; font-weight:800;">豆包</div>
          <div style="font-size:27px; line-height:1.7; opacity:.82; margin-top:12px;">响应快、日常好用、便宜</div>
        </div>
      </div>
    </div>
  </div>
  <div class="small" style="margin-top:22px;">模型能力与价格以各家官方最新信息为准。按官方定价，用多少付多少，课程不代售、不转售任何模型服务。</div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "前两行是『好但用不了』，后四行是国内直连的国产大脑。明确一条原则：模型按官方定价、用多少付多少，我们不代售。这页讲完自然引出下一页的现实问题。")

# ---------------- P11 国内的现实 ----------------
page("11-国内现实", "deep", """
<div class="wrap" style="justify-content:center; align-items:flex-start;">
  <div class="badge">直面一个现实</div>
  <h2 style="font-size:100px; margin-top:36px;">ChatGPT，国内<span style="color:#FFB088;">用不了</span></h2>
  <div class="sub" style="margin-top:32px; font-size:40px; max-width:1300px;">
    这不是门槛，这是<span class="hl" style="color:#fff;">我们换条路的起点</span>。你不需要：
  </div>
  <div style="display:flex; gap:32px; margin-top:56px; width:100%;">
    <div class="card" style="flex:1;"><div style="font-size:38px; font-weight:800;">✕ 折腾网络</div>
      <div style="font-size:29px; line-height:1.7; opacity:.82; margin-top:16px;">不需要任何网络魔法，家里、公司、宿舍的网都行。</div></div>
    <div class="card" style="flex:1;"><div style="font-size:38px; font-weight:800;">✕ 找代充</div>
      <div style="font-size:29px; line-height:1.7; opacity:.82; margin-top:16px;">不需要代充、代注册，不把账号交到陌生人手里。</div></div>
    <div class="card" style="flex:1;"><div style="font-size:38px; font-weight:800;">✕ 怕封号</div>
      <div style="font-size:29px; line-height:1.7; opacity:.82; margin-top:16px;">不需要担心账号随时被封，国产服务明明白白。</div></div>
  </div>
  <div style="font-size:44px; font-weight:800; margin-top:64px;">
    那就换一颗<span class="orange">国产大脑</span>——而且，换起来比你想的简单得多。
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "语气要坦然：这是事实，不是遗憾。三个『不需要』逐条念，打消顾虑。最后一句是过渡——下一页给解法。记住：绝不教任何绕路方法。")

# ---------------- P12 解法 ----------------
page("12-解法", "deep", """
<div class="wrap">
  <div class="badge">我们的解法</div>
  <h2 style="margin-top:26px;">课上<span style="color:#FFB088;">带你装好</span> + <span style="color:#FFB088;">一键切换</span>国产大脑</h2>
  <div class="sub" style="margin-top:16px;">不用自己折腾——三步，十分钟，跟着课上做就跑起来了。</div>
  <div style="display:flex; gap:36px; margin-top:48px; flex:1;">
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:20px;">
      <div class="num">1</div>
      <div style="font-size:40px; font-weight:800;">跟装官方版</div>
      <div style="font-size:29px; line-height:1.75; opacity:.82;">课上跟着讲师装官方版本，Mac / Windows 都有对应流程。不要求会写代码，不要求敲命令。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:20px;">
      <div class="num">2</div>
      <div style="font-size:40px; font-weight:800;">打开切换器</div>
      <div style="font-size:29px; line-height:1.75; opacity:.82;">课程手把手带你申请自己的模型账号（官方渠道、费用自理），填进切换器。</div>
    </div>
    <div class="card" style="flex:1; display:flex; flex-direction:column; gap:20px;">
      <div class="num">3</div>
      <div style="font-size:40px; font-weight:800;">开始干活</div>
      <div style="font-size:29px; line-height:1.75; opacity:.82;">想用哪个大脑点哪个，随时换。从此「用不上」三个字与你无关。</div>
    </div>
    <div class="card" style="width:520px; background:rgba(255,255,255,.09); border:2px solid rgba(255,255,255,.28);">
      <div class="chip" style="width:fit-content; margin-bottom:22px;">模型切换器 · 界面示意</div>
      <div style="display:flex; flex-direction:column; gap:16px;">
        <div class="card" style="padding:20px 26px; display:flex; justify-content:space-between; align-items:center; background:rgba(255,107,53,.22); border-color:rgba(255,140,90,.5);">
          <div><div style="font-size:31px; font-weight:800;">DeepSeek</div><div class="small">国内直连 · 性价比高</div></div>
          <div style="width:30px; height:30px; border-radius:50%; background:#FF7A45; box-shadow:0 0 18px rgba(255,122,69,.8);"></div></div>
        <div class="card" style="padding:20px 26px; display:flex; justify-content:space-between; align-items:center;">
          <div><div style="font-size:31px; font-weight:700;">通义千问</div><div class="small">国内直连</div></div>
          <div style="width:30px; height:30px; border-radius:50%; border:2.5px solid rgba(255,255,255,.4);"></div></div>
        <div class="card" style="padding:20px 26px; display:flex; justify-content:space-between; align-items:center;">
          <div><div style="font-size:31px; font-weight:700;">Kimi</div><div class="small">国内直连</div></div>
          <div style="width:30px; height:30px; border-radius:50%; border:2.5px solid rgba(255,255,255,.4);"></div></div>
        <div class="card" style="padding:20px 26px; display:flex; justify-content:space-between; align-items:center; opacity:.6;">
          <div><div style="font-size:31px; font-weight:700;">其他模型</div><div class="small">有账号就能加</div></div>
          <div style="width:30px; height:30px; border-radius:50%; border:2.5px solid rgba(255,255,255,.3);"></div></div>
      </div>
    </div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "这页是转化钩子：别的课要你自己折腾，我们课上手把手带你装好、当场跑通。注意口径：模型账号学员自己官方渠道申请、费用自理，我们只教流程。右侧是切换器示意，第2章会有真实操作演示。")

# ---------------- P13 15 项目 ----------------
page("13-课程地图", "light", """
<div class="wrap">
  <div class="badge blue">接下来的路</div>
  <h2 style="margin-top:24px;">15 个实战项目，<span class="orange">15 个带走的成品</span></h2>
  <div style="display:grid; grid-template-columns:repeat(5,1fr); gap:20px; margin-top:40px; flex:1;">
    <div class="card" style="padding:18px 22px;"><div class="num blue" style="width:46px; height:46px; font-size:23px;">1</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">安装与<br>国产模型配置</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num blue" style="width:46px; height:46px; font-size:23px;">2</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">界面与<br>工作模式</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num blue" style="width:46px; height:46px; font-size:23px;">3</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">第一个<br>技能包</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">4</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">一键生成<br>可编辑 PPT</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">5</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">数据整理<br>与分析</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">6</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">复刻<br>电商详情图</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">7</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">带货短视频<br>与自动剪辑</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num blue" style="width:46px; height:46px; font-size:23px;">8</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">个人<br>知识库</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">9</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">图文卡<br>量产</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num blue" style="width:46px; height:46px; font-size:23px;">10</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">接入<br>办公文档</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">11</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">搭一个<br>小程序/工具</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">12</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">数字人<br>智能体</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">13</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">故事板<br>短视频</div></div>
    <div class="card" style="padding:18px 22px;"><div class="num" style="width:46px; height:46px; font-size:23px;">14</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">特效<br>剪辑进阶</div></div>
    <div class="card" style="padding:18px 22px; background:rgba(255,107,53,.12); border-color:rgba(255,107,53,.35);"><div class="num" style="width:46px; height:46px; font-size:23px; background:linear-gradient(135deg,#1e2f7a,#3352c9); box-shadow:0 12px 28px rgba(30,47,122,.4);">15</div><div style="font-size:25px; font-weight:800; margin-top:10px; line-height:1.42;">结营全案<br>你的工作站</div></div>
  </div>
  <div class="small" style="margin-top:22px;">每节课 = 一份教程文档 + 一个能带走的成品。报菜名不用记，混个眼熟就行。</div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>第一章 · 看懂智能体</span></div>
""", "报菜名环节，语速放快、气氛拉起来。不用学员记住，混眼熟即可。最后橙色格子是结营项目——『搭一个属于你的智能体工作站』，是全课的高潮。")

# ---------------- P14 封底 ----------------
page("14-封底", "deep", """
<div class="wrap" style="justify-content:center; align-items:flex-start;">
  <div class="badge">第一章 · 完</div>
  <h2 style="font-size:96px; margin-top:34px;">下一节：<br>把智能体<span style="color:#FFB088;">装进你的电脑</span></h2>
  <div style="display:flex; gap:30px; margin-top:56px; width:100%;">
    <div class="card" style="flex:1;"><div class="num" style="width:60px; height:60px; font-size:28px;">1</div>
      <div style="font-size:33px; font-weight:800; margin-top:18px;">复述一遍今天的分工</div>
      <div class="small" style="margin-top:10px; font-size:27px;">用自己的话说清：模型是什么、智能体是什么</div></div>
    <div class="card" style="flex:1;"><div class="num" style="width:60px; height:60px; font-size:28px;">2</div>
      <div style="font-size:33px; font-weight:800; margin-top:18px;">圈出你最想让 AI 干的活</div>
      <div class="small" style="margin-top:10px; font-size:27px;">下节课起，它就是你的第一个实操作业</div></div>
    <div class="card" style="flex:1;"><div class="num" style="width:60px; height:60px; font-size:28px;">3</div>
      <div style="font-size:33px; font-weight:800; margin-top:18px;">准备一台能上网的电脑</div>
      <div class="small" style="margin-top:10px; font-size:25px;">Mac 或 Windows 都可以，课上带着装好</div></div>
  </div>
  <div style="display:flex; gap:20px; margin-top:64px;">
    <div class="chip">更新免费</div><div class="chip">助教答疑</div>
    <div class="chip">全套配套文档</div><div class="chip">无进阶课 · 无二次收费</div>
  </div>
</div>
<div class="foot"><span>AI 智能体实战训练营</span><span>下一节见 · 带上电脑</span></div>
""", "收尾三件事念一遍，制造下一节的期待。承诺四件套（更新免费/助教答疑/配套文档/无二次收费）再敲一次黑板，这是打消『引流课』顾虑的关键。")

# ---------------- 渲染 ----------------
async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        ctx = await browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
        pg = await ctx.new_page()
        for name, html, _ in PAGES:
            f = OUT / f"{name}.html"
            f.write_text(html, encoding="utf-8")
            await pg.goto(f.as_uri())
            await pg.wait_for_load_state("networkidle")
            (PNG / f"{name}.png").unlink(missing_ok=True)
            await pg.screenshot(path=str(PNG / f"{name}.png"))
            print("rendered", name)
        await browser.close()

asyncio.run(main())

# ---------------- 拼 PPT ----------------
from pptx import Presentation
from pptx.util import Inches
prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
blank = prs.slide_layouts[6]
for name, _, notes in PAGES:
    s = prs.slides.add_slide(blank)
    s.shapes.add_picture(str(PNG / f"{name}.png"), 0, 0, width=prs.slide_width, height=prs.slide_height)
    s.notes_slide.notes_text_frame.text = notes
out = OUT.parent / "第一章-看懂智能体.pptx"
prs.save(str(out))
print("PPT saved:", out, "slides:", len(PAGES))
