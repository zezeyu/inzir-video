import { Globe, Image, Mic, Settings2, Store } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "../components/PageHeader";
import { Card, CardBody } from "../components/ui/card";
import { useI18n, type Lang } from "../lib/i18n";
import { cn } from "../lib/utils";

export function Settings() {
  const { lang, setLang, t } = useI18n();
  const nav = useNavigate();

  const shortcuts = [
    { to: "/shops", icon: Store, title: "我的店铺", desc: "店铺信息填一次一直用" },
    { to: "/materials", icon: Image, title: "我的素材", desc: "上传和管理实拍视频照片" },
    { to: "/voice", icon: Mic, title: "音色选择", desc: "选一个默认声音" },
  ];

  return (
    <div>
      <PageHeader title="设置" sub="不常用的都在这里" backTo="/" />

      <div className="text-[15px] font-extrabold mt-6 mb-3">语言</div>
      <Card>
        <CardBody className="flex gap-2.5">
          {(["zh", "en"] as Lang[]).map((l) => (
            <button
              key={l}
              onClick={() => setLang(l)}
              className={cn(
                "px-5 py-2 rounded-full text-sm border transition-colors flex items-center gap-2",
                lang === l
                  ? "bg-primary border-primary text-white font-bold"
                  : "border-line text-ink-soft hover:border-primary/40",
              )}
            >
              <Globe size={15} />
              {l === "zh" ? "中文" : "English"}
            </button>
          ))}
        </CardBody>
      </Card>

      <div className="text-[15px] font-extrabold mt-8 mb-3">快捷入口</div>
      <div className="grid grid-cols-3 gap-4">
        {shortcuts.map((s) => (
          <button
            key={s.to}
            onClick={() => nav(s.to)}
            className="card p-6 text-left transition-all hover:-translate-y-1 hover:shadow-lift border-[1.5px] border-transparent hover:border-primary/20"
          >
            <div className="w-11 h-11 rounded-[13px] bg-primary-tint flex items-center justify-center">
              <s.icon className="text-primary" size={22} />
            </div>
            <div className="text-[15px] font-extrabold mt-3">{s.title}</div>
            <div className="text-ink-mute text-[13px] mt-1">{s.desc}</div>
          </button>
        ))}
      </div>

      <div className="text-[15px] font-extrabold mt-8 mb-3">关于</div>
      <Card>
        <CardBody className="flex items-center gap-4">
          <div className="w-11 h-11 rounded-[13px] bg-primary flex items-center justify-center shrink-0">
            <Settings2 className="text-white" size={22} />
          </div>
          <div>
            <div className="font-extrabold text-[15px]">{t("app.name")}</div>
            <div className="text-ink-mute text-[13px] mt-0.5">
              桌面版 v0.1.0 · 视频引擎与之前完全一致
            </div>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
