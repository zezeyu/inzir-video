import { createContext, useCallback, useContext, useState, type ReactNode } from "react";


const dict = {
  zh: {
    "app.name": "引知智影",
    "nav.create": "创作",
    "nav.home": "首页",
    "nav.createVideo": "做视频",
    "nav.viral": "找视频灵感",
    "nav.assets": "资产",
    "nav.works": "我的作品",
    "nav.materials": "我的素材",
    "nav.shops": "我的店铺",
    "nav.prefs": "偏好",
    "nav.voice": "音色选择",
    "nav.digitalHuman": "数字人",
    "nav.settings": "设置",
    "license.current": "当前套餐",
    "license.active": "已开通",
    "license.inactive": "尚未开通软件授权",
    "license.unavailable": "授权状态暂不可用",
    "home.greeting": "今天想做点什么？",
    "home.greetingSub": "告诉我你的店铺和想说的内容，剩下的交给我。",
    "home.startVideo": "开始做视频",
    "home.quickStart": "快速开始",
    "home.agentAccess": "智能体接入",
    "home.making": "正在制作",
    "home.recentWorks": "最近的作品",
    "home.viewProgress": "查看进度",
    "home.newVideo": "做一条新视频",
    "home.newVideoDesc": "四步就好，全程跟着提示走",
    "home.howFar": "看看做到哪了",
    "wizard.title": "做一条新视频",
    "wizard.sub": "四步就好，每步只回答一个问题",
    "wizard.step1": "用什么画面",
    "wizard.step2": "想说什么",
    "wizard.step3": "套什么包装",
    "wizard.aiStep3": "AI 导演",
    "wizard.aiSourceHint": "选「AI 生成画面」会按文案生成新镜头，并自动合成配音、字幕和配乐。开始前会先显示预计积分。",
    "wizard.aiSourceNext": "下一步确认文案，再选创作类型。AI 导演会按类型写镜头提示词，声音自动配好；无需选择模板或音色。",
    "wizard.aiScriptHint": "先写主题，再生成或编辑文案。确认的文案会用于逐句生成画面和自动配音。",
    "wizard.aiStyleTitle": "想拍成哪一种？",
    "wizard.aiStyleHint": "选一个创作类型，AI 导演会按对应的镜头方法写提示词。配音、字幕与配乐自动处理；下一步先看预计积分。",
    "wizard.aiVoiceTitle": "自动配音用什么声音？",
    "wizard.autoVoiceHint": "不选就自动使用默认声音，成片仍会有配音。",
    "wizard.autoVoiceLabel": "自动配音 · 默认声音",
    "wizard.aiScriptRequired": "先生成或填写文案，才能估算画面用量",
    "wizard.aiModeRequired": "请先选一个创作类型",
    "wizard.step4": "确认出片",
    "wizard.configureVideo": "配置画面服务",
    "wizard.changeVideo": "更换画面服务",
    "wizard.videoSetupRequired": "请先配置画面服务并查看用量，再开始生成",
    "wizard.videoSetupHint": "画面服务尚未配置，请返回第一步填写口令。",
    "progress.unavailableTitle": "暂时看不到制作进度",
    "progress.unavailableDetail": "任务可能已移走或连接中断。请重试，或回首页查看。",
    "progress.retry": "重新查看",
    "progress.home": "回首页",
    "result.mediaUnavailable": "成片暂不可用",
    "result.mediaUnavailableHint": "视频暂时无法打开，请稍后重新查看。",
    "wizard.next": "下一步",
    "wizard.prev": "上一步",
    "common.back": "返回上一页",
    "common.loading": "正在加载…",
    "common.empty": "这里空空如也",
    "common.confirm": "确定",
    "common.cancel": "取消",
  },
  en: {
    "app.name": "Inzir Video",
    "nav.create": "Create",
    "nav.home": "Home",
    "nav.createVideo": "New Video",
    "nav.viral": "Video Ideas",
    "nav.assets": "Assets",
    "nav.works": "My Works",
    "nav.materials": "My Materials",
    "nav.shops": "My Shops",
    "nav.prefs": "Preferences",
    "nav.voice": "Voices",
    "nav.digitalHuman": "Digital Human",
    "nav.settings": "Settings",
    "license.current": "Current plan",
    "license.active": "Active",
    "license.inactive": "Software license not activated",
    "license.unavailable": "License status unavailable",
    "home.greeting": "What shall we make today?",
    "home.greetingSub": "Tell me your shop and your idea — I'll handle the rest.",
    "home.startVideo": "Start a video",
    "home.quickStart": "Quick start",
    "home.agentAccess": "Connect your assistant",
    "home.making": "In progress",
    "home.recentWorks": "Recent works",
    "home.viewProgress": "View progress",
    "home.newVideo": "Make a new video",
    "home.newVideoDesc": "Four steps, just follow along",
    "home.howFar": "Check progress",
    "wizard.title": "Make a new video",
    "wizard.sub": "Four steps, one question each",
    "wizard.step1": "Footage",
    "wizard.step2": "Message",
    "wizard.step3": "Style",
    "wizard.aiStep3": "AI director",
    "wizard.aiSourceHint": "AI generated visuals create new shots from your script, then add narration, captions and music. You'll see estimated credits before starting.",
    "wizard.aiSourceNext": "Confirm the script, then choose a creative type. The AI director writes shot prompts for that type; narration is automatic. No template or voice selection is needed.",
    "wizard.aiScriptHint": "Enter a topic, then generate or edit the script. The confirmed script guides each new shot and its narration.",
    "wizard.aiStyleTitle": "What kind of video?",
    "wizard.aiStyleHint": "Choose a creative type. The AI director uses its shot rules to write prompts. Narration, captions and music are automatic; review estimated credits next.",
    "wizard.aiVoiceTitle": "Which voice should narrate?",
    "wizard.autoVoiceHint": "Leave this unselected to narrate with the default voice.",
    "wizard.autoVoiceLabel": "Automatic narration · Default voice",
    "wizard.aiScriptRequired": "Generate or enter a script to estimate visual usage.",
    "wizard.aiModeRequired": "Choose a creative type first.",
    "wizard.step4": "Confirm",
    "wizard.configureVideo": "Set up video service",
    "wizard.changeVideo": "Change video service",
    "wizard.videoSetupRequired": "Set up a video service and review usage before generating.",
    "wizard.videoSetupHint": "Set up a video service in the first step.",
    "progress.unavailableTitle": "Progress is unavailable",
    "progress.unavailableDetail": "The task may have moved or the connection was lost. Try again or return Home.",
    "progress.retry": "Try again",
    "progress.home": "Home",
    "result.mediaUnavailable": "Video unavailable",
    "result.mediaUnavailableHint": "This video cannot be opened right now. Please try again later.",
    "wizard.next": "Next",
    "wizard.prev": "Back",
    "common.back": "Back",
    "common.loading": "Loading…",
    "common.empty": "Nothing here yet",
    "common.confirm": "OK",
    "common.cancel": "Cancel",
  },
} as const;

export type Lang = keyof typeof dict;
export type I18nKey = keyof (typeof dict)["zh"];

const LANG_KEY = "inzir.lang";

const I18nCtx = createContext<{
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (k: I18nKey) => string;
}>({
  lang: "zh",
  setLang: () => {},
  t: (k) => dict.zh[k] ?? k,
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem(LANG_KEY);
    return saved === "en" || saved === "zh" ? saved : "zh";
  });
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem(LANG_KEY, l);
  }, []);
  const t = useCallback((k: I18nKey) => dict[lang][k] ?? k, [lang]);
  return (
    <I18nCtx.Provider value={{ lang, setLang, t }}>
      {children}
    </I18nCtx.Provider>
  );
}

export const useI18n = () => useContext(I18nCtx);
