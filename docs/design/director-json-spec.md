# 剪辑指导 JSON 方案（导演方案）v0.1 —— 设计稿

> 状态：设计提案（2026-10-08，产品负责人提出"AI 自动按格式把内容和剪辑手法
> 生成好，按文案自动精剪，用户不需要看到这些操作"）。落地分期见文末。

## 1. 思路

用户只给**一句话需求**（+ 可选题材）→ AI 产出一份完整「拍摄剪辑方案」JSON：
**标题 + 口播文案 + 逐句剪辑指导**。用户只看文案（可改），引擎执行 JSON。
用户全程只经历三步：说一句 → 看文案改两句 → 拿成片。

关键取舍：

- **文案是方案的"灵魂"，必须人看人改**——生成前确认，不是生成后才看到。
- **句长时间轴不在 JSON 里写死**——配音先行定句长（现状管线如此）：TTS 之后
  实际句长时间轴回填到每句，JSON 只写"每句怎么处理"，不写"每句几秒"。
  唯一例外是标题这种**固定窗口**叠加（0~3s 出现）。
- 剪辑指导字段全部**可缺省**：缺省 = 走现有包装模板（packaging preset），
  保证历史任务与"没有方案"的路径零破坏。

## 2. Schema（v1）

```json
{
  "version": 1,
  "title": {
    "text": "汽车托运三千公里，到底怎么收费？",
    "show": { "start_sec": 0, "end_sec": 3, "position": "top_center" },
    "style_id": "open_headline"
  },
  "voiceover": {
    "language": "zh",
    "tone": "实在老板（直来直去报实价）",
    "sentences": [
      { "id": "s1", "text": "三千多公里你不会真的托运回去吧？",
        "role": "hook", "emphasis": ["三千多公里"], "pause_after_sec": 0.5 },
      { "id": "s2", "text": "现在汽车托运每公里不到5毛钱，比油费还划算",
        "role": "point", "emphasis": ["不到5毛钱"], "pause_after_sec": 0.4 },
      { "id": "s3", "text": "热门线路：海口到北京2700公里只要1800元，三亚到武汉1800公里只要1100元",
        "role": "proof", "emphasis": ["1800元", "1100元"], "pause_after_sec": 0.4 },
      { "id": "s4", "text": "还想知道哪条线路价格，打在评论区",
        "role": "cta", "emphasis": ["打在评论区"], "pause_after_sec": 0 }
    ]
  },
  "visuals": [
    { "sentence_id": "s1", "source": "local|stock|ai", "hint": "运车板车在高速上行驶",
      "camera": "push_in|pull_out|pan|static", "mood": "赶路" },
    { "sentence_id": "s2", "source": "stock", "hint": "便宜、划算、省钱的画面意象", "camera": "static" }
  ],
  "editing": {
    "subtitle_style": "hot_quote",
    "transition": "ZoomIn",
    "clip_duration_sec": 3,
    "packaging_id": "quote"
  },
  "audio": { "voice_template": "hot_pitch", "bgm": { "mood": "energetic", "volume": 0.2 } }
}
```

字段语义：

| 字段 | 谁消费 | 缺省行为 |
|---|---|---|
| `title` | text_templates 标题引擎（`style_id` = TEXT_TEMPLATES id）；`show` 固定窗口叠加 | 不写 = 不加标题条 |
| `voiceover.sentences[]` | 拼成全文进 TTS；`pause_after_sec` = `[pause: Ns]` 标记 | 无 = 现有分句节奏 |
| `emphasis` | 字幕花字词级强调（高亮/描边色） | 不写 = 整句统一样式 |
| `role` | 钩子/卖点/证据/引导——决定包装内的字幕语气与花字节奏 | 无 = 统一处理 |
| `visuals[].source=local` | 本地素材匹配（按 `hint` 对位，P1 内容对位前按顺序） | 无 = 按文案顺序 |
| `visuals[].source=stock` | 搜索词 = `hint`（翻译后） | 现有 generate_terms 路径 |
| `visuals[].source=ai` | prompt_director：句意 + `camera` 运镜 + 风格锚点 | 现有 P0 路径 |
| `editing.*` | 覆盖 packaging preset 的同名项 | 无 = 照包装模板 |
| `audio.*` | output_templates 配音模板 / BGM | 无 = 智能推荐 |

## 3. 引擎落点（全部复用现有缝）

1. **方案生成器**（新 `app/services/director.py`）：LLM 出 JSON → Pydantic
   校验 → 坏 JSON 重试一次 → 降级为"只出文案"（现有路径）。
2. **确认页**（第②步改造为"方案确认"）：标题 + 逐句文案（可改可删句可加句）
   + 画面方向一行摘要；点「就按这个做」才进剪辑。改文案时 JSON 同步改。
3. **任务层**：`params.video_script` = sentences 拼文（现状）；`params.director_plan`
   = 整份 JSON（新可选字段，None = 旧路径）；prompt_director 读 visuals；
   generate_terms 读 hints；标题/强调/role 在合成阶段消费。
4. **配音先行**：TTS 后句长时间轴回填 sentences[].actual_start/end，字幕、
   镜头切换都对这个轴。

## 4. 分期

- **P0**：director.py 方案生成器 + 第②步确认页（文案人看人改）+ 管线吃
  title/sentences（其余字段透传不消费）。验收：汽车托运例子一键出方案，
  文案确认页可见可改，改后成片用改后的。
- **P1**：emphasis 进字幕花字、camera/hint 进 prompt_director 与搜索词、
  role 驱动花字节奏、editing 覆盖 packaging。
- **P2**：local 素材按句意内容对位（`hint` ↔ 素材标签/文件名/内容）；
  标题位置/窗口参数化到 UI。

## 5. 反例（这个方案要防住的）

- 文案在生成后才可见（2026-10-08 用户实报"整条视频生成完了才知道文案"）。
- 四字主题当全量输入导致"知识科普"写成儿童电路实验（门不对题实案）。
- 素材与文案零对位、无一致性护栏。
