import { useQuery } from "@tanstack/react-query";
import { Check, ImagePlus, Loader2, Sparkles, Upload } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { CoverCard } from "../components/CoverCard";
import { Stepper } from "../components/Stepper";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { get, mediaUrl } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { useWizard } from "../lib/wizard";
import { cn } from "../lib/utils";

interface VideoSource {
  id: string;
  name: string;
  desc: string;
  engine_source: string;
  ready: boolean;
}

interface Material {
  id: string;
  name: string;
  kind: string;
  media_url: string;
}

function Step1() {
  const wiz = useWizard();
  const sourcesQ = useQuery({
    queryKey: ["video-sources"],
    queryFn: () => get<VideoSource[]>("/api/options/video-sources"),
  });
  const materialsQ = useQuery({
    queryKey: ["materials"],
    queryFn: () => get<Material[]>("/api/materials?kind=video"),
    enabled: wiz.source === "local",
  });

  const sources = sourcesQ.data ?? [];
  const materials = (materialsQ.data ?? []).slice(0, 10);

  return (
    <Card>
      <CardBody>
        <div className="text-[19px] font-extrabold">这条视频的画面用什么？</div>
        <div className="hint mb-5">
          选了「用我的素材」，你挑的画面就直接进视频；不想挑就交给 AI。
        </div>

        {sourcesQ.isLoading ? (
          <div className="flex items-center gap-2 text-ink-mute text-sm py-6">
            <Loader2 className="animate-spin" size={16} />
            正在加载…
          </div>
        ) : (
          <div className="grid grid-cols-3 gap-3">
            {sources.map((s) => {
              const sel = wiz.source === s.id;
              return (
                <button
                  key={s.id}
                  onClick={() => wiz.set({ source: s.id as never })}
                  className={cn(
                    "rounded-2xl border-[1.5px] p-5 text-left transition-all",
                    sel
                      ? "border-primary bg-primary-tint/50 shadow-primary"
                      : "border-line bg-white hover:border-primary/40",
                  )}
                >
                  <div className="flex items-center gap-2.5 mb-2">
                    <span
                      className={cn(
                        "w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors",
                        sel ? "border-primary bg-primary" : "border-line",
                      )}
                    >
                      {sel && <Check size={12} strokeWidth={3.5} className="text-white" />}
                    </span>
                    {s.id !== "local" && (
                      <Sparkles size={15} className="text-primary" />
                    )}
                    <span className="font-bold text-[15px]">{s.name}</span>
                  </div>
                  <div className="text-ink-soft text-[13px] leading-relaxed">
                    {s.desc}
                  </div>
                  {s.id !== "local" && !s.ready && (
                    <div className="text-warn text-xs mt-2 font-bold">
                      还没配置，去设置里配好再用
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        )}

        {wiz.source === "local" && (
          <div className="mt-7">
            <div className="flex items-center justify-between mb-3.5">
              <div className="font-bold text-[15px]">
                从素材库挑{" "}
                <span className="text-ink-mute font-normal text-[13px]">
                  （已选 {wiz.materialIds.length}）
                </span>
              </div>
              <div className="flex gap-2.5">
                <Button size="sm">
                  <ImagePlus size={15} />
                  添加素材
                </Button>
                <Button size="sm" variant="outline">
                  <Upload size={15} />
                  从电脑上传
                </Button>
              </div>
            </div>
            {materialsQ.isLoading ? (
              <div className="flex items-center gap-2 text-ink-mute text-sm py-6">
                <Loader2 className="animate-spin" size={16} />
                正在加载素材…
              </div>
            ) : (
              <div className="grid grid-cols-5 gap-3">
                {materials.map((m) => (
                  <CoverCard
                    key={m.id}
                    selected={wiz.materialIds.includes(m.id)}
                    onToggle={() => wiz.toggleMaterial(m.id)}
                    cover={mediaUrl(m.media_url)}
                    className="[&>div:first-child]:h-[104px]"
                  />
                ))}
                {materials.length === 0 && (
                  <div className="col-span-5 text-center text-ink-mute text-sm py-8 card">
                    素材库是空的，点「从电脑上传」加几段视频吧
                  </div>
                )}
              </div>
            )}
            <div className="hint">
              点卡片即选即用。一个都没选也不影响，AI 会自动配好。
            </div>
          </div>
        )}

        {wiz.source !== "local" && (
          <div className="mt-7 rounded-2xl bg-primary-tint/60 p-6 flex gap-4 items-start">
            <div className="w-11 h-11 rounded-[13px] bg-white flex items-center justify-center shrink-0 shadow-soft">
              <Sparkles className="text-primary" size={22} />
            </div>
            <div>
              <div className="font-bold text-[15px]">
                {sources.find((s) => s.id === wiz.source)?.name}
              </div>
              <div className="text-ink-soft text-[13.5px] mt-1.5 leading-relaxed">
                做视频时按你的文案自动准备画面。想用自己的画面，随时可以切回「用我的素材」。
              </div>
            </div>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

function StepPlaceholder({ n }: { n: number }) {
  const wiz = useWizard();
  return (
    <Card>
      <CardBody className="text-center py-14">
        <div className="text-ink-mute text-sm">第 {n} 步界面即将到来</div>
        <Button
          variant="outline"
          className="mt-5"
          onClick={() => wiz.set({ step: n - 1 })}
        >
          返回上一步
        </Button>
      </CardBody>
    </Card>
  );
}

export function Wizard() {
  const { t } = useI18n();
  const nav = useNavigate();
  const wiz = useWizard();
  const steps = [
    { key: "s1", label: t("wizard.step1") },
    { key: "s2", label: t("wizard.step2") },
    { key: "s3", label: t("wizard.step3") },
    { key: "s4", label: t("wizard.step4") },
  ];

  const summary = [
    wiz.source === "local"
      ? `画面：我的素材 ${wiz.materialIds.length} 条`
      : `画面：${wiz.source === "stock" ? "AI 自动配" : "AI 生成"}`,
    wiz.subject ? `主题：${wiz.subject.slice(0, 12)}` : null,
  ].filter(Boolean);

  return (
    <div>
      <div className="page-title">{t("wizard.title")}</div>
      <div className="page-sub">{t("wizard.sub")}</div>

      <Stepper
        steps={steps}
        current={wiz.step}
        onGo={(n) => wiz.set({ step: n })}
      />

      {summary.length > 0 && (
        <div className="flex gap-2 mb-5 flex-wrap">
          {summary.map((s) => (
            <span
              key={s}
              className="inline-flex items-center bg-canvas text-ink-soft rounded-full px-4 py-1.5 text-[13px]"
            >
              {s}
            </span>
          ))}
        </div>
      )}

      {wiz.step === 1 && <Step1 />}
      {wiz.step !== 1 && <StepPlaceholder n={wiz.step} />}

      <div className="flex justify-between mt-6">
        <Button
          variant="outline"
          disabled={wiz.step === 1}
          onClick={() => wiz.set({ step: wiz.step - 1 })}
        >
          ← {t("wizard.prev")}
        </Button>
        {wiz.step < 4 ? (
          <Button onClick={() => wiz.set({ step: wiz.step + 1 })}>
            {t("wizard.next")}：{steps[wiz.step].label} →
          </Button>
        ) : (
          <Button size="lg" className="!w-auto px-10" onClick={() => nav("/")}>
            开始制作
          </Button>
        )}
      </div>
    </div>
  );
}
