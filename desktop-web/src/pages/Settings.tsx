import {
  Bot,
  Check,
  CheckCircle2,
  Database,
  Download,
  Globe,
  Image,
  Loader2,
  Mic,
  Play,
  Settings2,
  ShieldCheck,
  Stethoscope,
  Store,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PageHeader } from "../components/PageHeader";
import { Card, CardBody } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { ApiError, downloadFile, get, post, postForm, put } from "../lib/api";
import { openExternalUrl } from "../lib/openExternal";
import { useI18n, type Lang } from "../lib/i18n";
import { cn } from "../lib/utils";
import { PublishAccounts } from "../components/PublishAccounts";
import { AgentApiCard } from "../components/AgentApiCard";
import { LicenseCard } from "../components/LicenseCard";

interface LlmProvider {
  id: string;
  label: string;
  requires_api_key: boolean;
  requires_model_name: boolean;
  requires_base_url: boolean;
  show_api_key: boolean;
  show_base_url: boolean;
  default_model: string;
  default_base_url: string;
  model_name: string;
  base_url: string;
  api_key_url: string;
  tips: string;
  has_api_key: boolean;
  api_key_masked: string;
}

interface SettingsData {
  llm: {
    provider: string;
    provider_order: string[];
    providers: LlmProvider[];
    has_api_key: boolean;
    api_key_tail: string;
    api_key_masked: string;
    model_name: string;
    base_url: string;
    api_key_url: string;
  };
  voice_engine: {
    engine: string;
    engines: Array<{ id: string; label: string; free: boolean; enabled: boolean; ready: boolean; api_key_url?: string }>;
    api_key_masked: string;
    clone: {
      provider: string;
      providers: Array<{ id: string; label: string; enabled: boolean; api_key_url?: string }>;
      has_api_key: boolean;
      api_key_tail: string;
      api_key_masked: string;
      model_id: string;
      base_url: string;
    };
  };
  material: {
    sources: Array<{ id: string; label: string; has_key: boolean; api_key_masked: string }>;
  };
  interface: { language: string; hide_log: boolean };
  key_backup: { key_count: number };
  cache: { dir: string; file_count: number; total_size_human: string };
  diagnostics: { version: string; tasks_total: number };
}

function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: () => get<SettingsData>("/api/settings"),
  });
}

function CardTitle({ icon: Icon, title, sub }: { icon: typeof Bot; title: string; sub?: string }) {
  return (
    <div className="flex items-center gap-3 mb-4">
      <div className="w-9 h-9 rounded-xl bg-primary-tint flex items-center justify-center shrink-0">
        <Icon size={17} className="text-primary" />
      </div>
      <div>
        <div className="font-extrabold text-[15px]">{title}</div>
        {sub && <div className="text-ink-mute text-xs mt-0.5">{sub}</div>}
      </div>
    </div>
  );
}

function FieldLabel({ children }: { children: React.ReactNode }) {
  return <label className="text-sm font-bold block mb-1.5">{children}</label>;
}

/* ---------------- AI 服务 ---------------- */
function LlmCard() {
  const qc = useQueryClient();
  const { data } = useSettings();
  const llm = data?.llm;
  const [provider, setProvider] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [modelName, setModelName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [dirty, setDirty] = useState(false);
  const [testMsg, setTestMsg] = useState("");
  const [testOk, setTestOk] = useState<boolean | null>(null);
  const [testing, setTesting] = useState(false);

  const spec = llm?.providers.find((p) => p.id === (dirty ? provider : llm.provider));
  const cur = dirty ? provider : (llm?.provider ?? "");

  const saveM = useMutation({
    mutationFn: () =>
      put("/api/settings/llm", {
        provider: cur,
        ...(apiKey ? { api_key: apiKey } : {}),
        model_name: modelName,
        base_url: baseUrl,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setDirty(false);
      setApiKey("");
    },
  });

  const test = async () => {
    setTesting(true);
    setTestMsg("");
    setTestOk(null);
    try {
      const r = await post<{ success: boolean; message: string }>("/api/settings/test-connection", {
        group: "llm",
        provider: cur,
      });
      setTestMsg(r.message);
      setTestOk(r.success);
    } catch (e) {
      setTestMsg(e instanceof ApiError ? e.message : "测试失败，请稍后重试");
      setTestOk(false);
    } finally {
      setTesting(false);
    }
  };

  if (!llm) return null;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Bot} title="AI 服务" sub="写文案、做方案用的智能服务" />
        <div className="grid grid-cols-2 gap-4">
          <div className="col-span-2">
            <FieldLabel>服务商</FieldLabel>
            <select
              value={cur}
              onChange={(e) => {
                setProvider(e.target.value);
                const next = llm.providers.find((p) => p.id === e.target.value);
                setModelName(next?.model_name ?? "");
                setBaseUrl(next?.base_url ?? "");
                setApiKey(""); // 切换服务商时清空输入，显示新服务商的口令状态
                setDirty(true);
              }}
              className="w-full rounded-xl border-[1.5px] border-line bg-white px-3.5 py-2.5 text-sm outline-none focus:border-primary"
            >
              {llm.providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>
          {spec?.show_api_key && (
            <div className="col-span-2">
              <FieldLabel>
                服务口令
                {spec.has_api_key && !apiKey && (
                  <span className="ml-2 text-xs font-normal text-green-600">
                    已保存，不改请留空
                  </span>
                )}
                {spec.api_key_url && (
                  <button
                    type="button"
                    onClick={() => openExternalUrl(spec.api_key_url)}
                    className="ml-2 text-xs font-normal text-primary hover:underline"
                  >
                    去官网获取口令 ↗
                  </button>
                )}
              </FieldLabel>
              <Input
                type="text"
                value={apiKey || (spec.has_api_key ? spec.api_key_masked : "")}
                onChange={(e) => {
                  setApiKey(e.target.value);
                  setDirty(true);
                }}
                onFocus={(e) => {
                  // 点进去就清空掩码，方便粘贴新口令
                  if (!apiKey && spec.has_api_key) {
                    setApiKey("");
                  }
                  e.target.select();
                }}
                placeholder={spec.has_api_key ? "" : "粘贴服务商给你的口令"}
                className="font-mono"
              />
              <div className="mt-1.5 text-xs text-ink-mute">
                {apiKey
                  ? "已输入新口令，点保存生效"
                  : spec.has_api_key
                    ? "显示的是掩码，不是真实口令；要换就直接粘贴新的"
                    : ""}
              </div>
            </div>
          )}
          {spec?.requires_model_name && (
            <div>
              <FieldLabel>模型档位</FieldLabel>
              <Input
                value={dirty ? modelName : llm.model_name}
                onChange={(e) => {
                  setModelName(e.target.value);
                  setDirty(true);
                }}
                placeholder={spec.default_model || "默认"}
              />
            </div>
          )}
          {spec?.show_base_url && (
            <div>
              <FieldLabel>服务地址</FieldLabel>
              <Input
                value={dirty ? baseUrl : llm.base_url}
                onChange={(e) => {
                  setBaseUrl(e.target.value);
                  setDirty(true);
                }}
                placeholder={spec.default_base_url || "默认"}
              />
            </div>
          )}
        </div>
        {llm.provider_order.length > 1 && (
          <div className="mt-4">
            <FieldLabel>已绑定服务的使用顺序</FieldLabel>
            <div className="space-y-2">
              {llm.provider_order.map((id, index) => (
                <div key={id} className="flex items-center justify-between rounded-xl border border-line px-3 py-2 text-sm">
                  <span>{index + 1}. {llm.providers.find((p) => p.id === id)?.label ?? id}</span>
                  <div className="flex gap-2">
                    {[-1, 1].map((step) => (
                      <button key={step} type="button" disabled={index + step < 0 || index + step >= llm.provider_order.length}
                        className="text-primary disabled:opacity-30"
                        onClick={async () => {
                          const order = [...llm.provider_order];
                          [order[index], order[index + step]] = [order[index + step], order[index]];
                          await put("/api/settings/llm", { provider: llm.provider, provider_order: order });
                          qc.invalidateQueries({ queryKey: ["settings"] });
                        }}>
                        {step < 0 ? "上移" : "下移"}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
        {spec?.tips && (
          <details className="mt-3 text-xs text-ink-mute">
            <summary className="cursor-pointer text-primary font-bold">配置说明</summary>
            <div className="mt-2 whitespace-pre-wrap leading-relaxed">{spec.tips}</div>
          </details>
        )}
        <div className="flex items-center gap-2.5 mt-4">
          <Button onClick={() => saveM.mutate()} disabled={saveM.isPending || !dirty}>
            {saveM.isPending && <Loader2 size={15} className="animate-spin" />}
            保存
          </Button>
          <Button variant="outline" onClick={test} disabled={testing}>
            {testing ? <Loader2 size={15} className="animate-spin" /> : <Check size={15} />}
            测试连接
          </Button>
          {/* Mimo 全家桶一键配置 */}
          {spec?.id === "mimo" && (
            <Button
              variant="outline"
              onClick={async () => {
                if (!apiKey && !spec.has_api_key) {
                  alert("请先填写 MiMo 服务口令");
                  return;
                }
                if (!confirm("用当前口令一键配置 MiMo 全家桶（AI 写文案 + 配音 + 声音克隆）？")) return;
                try {
                  await put("/api/settings/suite", {
                    provider: "mimo",
                    api_key: apiKey || undefined,
                  });
                  qc.invalidateQueries({ queryKey: ["settings"] });
                  alert("已一键配置：AI 服务、配音引擎、声音克隆都切到小米 MiMo");
                } catch (e: any) {
                  alert(e?.message || "配置失败");
                }
              }}
            >
              一键配全家桶
            </Button>
          )}
          {testMsg && (
            <span
              className={`text-sm flex items-center gap-1.5 ${
                testOk ? "text-green-600" : testOk === false ? "text-red-500" : "text-ink-soft"
              }`}
            >
              {testOk ? <CheckCircle2 size={15} /> : testOk === false ? <XCircle size={15} /> : null}
              {testMsg}
            </span>
          )}
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 声音引擎 ---------------- */
function VoiceEngineCard() {
  const qc = useQueryClient();
  const { data } = useSettings();
  const ve = data?.voice_engine;
  const [engine, setEngine] = useState("");
  const [dirty, setDirty] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [previewing, setPreviewing] = useState(false);
  const [previewErr, setPreviewErr] = useState("");
  const [cloneKey, setCloneKey] = useState("");
  const [cloneModel, setCloneModel] = useState("");
  const [cloneBaseUrl, setCloneBaseUrl] = useState("");
  const [cloneProvider, setCloneProvider] = useState("");
  const [cloneDirty, setCloneDirty] = useState(false);
  // 当前选中的克隆服务商短名（占位文案用，从引擎注册表动态取，不硬编码）
  const cloneSelShortLabel =
    ((ve?.clone?.providers ?? []).find((p) => p.id === (cloneProvider || ve?.clone?.provider))?.label || "")
      .replace(/（.*$/, "")
      .trim() || "克隆服务";
  const audioRef = useRef<HTMLAudioElement>(null);

  const saveM = useMutation({
    mutationFn: () =>
      put("/api/settings/voice_engine", {
        engine: dirty ? engine : ve?.engine,
        ...(apiKey ? { api_key: apiKey } : {}),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setDirty(false);
      setApiKey("");
    },
  });

  const saveCloneM = useMutation({
    mutationFn: () =>
      put("/api/settings/clone", {
        provider: cloneProvider || ve?.clone.provider || "voxcpm",
        api_key: cloneKey,
        model_id: cloneModel,
        base_url: cloneBaseUrl,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setCloneKey("");
      setCloneDirty(false);
    },
  });

  const preview = async () => {
    setPreviewing(true);
    setPreviewErr("");
    try {
      const r = await post<{ audio_url: string }>("/api/voices/preview-engine", {
        engine: dirty ? engine : ve?.engine,
      });
      if (audioRef.current) {
        audioRef.current.src = r.audio_url;
        await audioRef.current.play();
      }
    } catch (e) {
      // 试音失败要告诉用户，不再静默
      setPreviewErr(e instanceof ApiError ? e.message : "试音失败，检查网络后重试");
    } finally {
      setPreviewing(false);
    }
  };

  if (!ve) return null;
  const cur = dirty ? engine : ve.engine;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Mic} title="声音引擎" sub="配音用哪个服务" />
        <FieldLabel>配音引擎</FieldLabel>
        <select
          value={cur}
          onChange={(e) => {
            setEngine(e.target.value);
            setDirty(true);
          }}
          className="w-full rounded-xl border-[1.5px] border-line bg-white px-3.5 py-2.5 text-sm outline-none focus:border-primary"
        >
          {ve.engines.map((e) => (
            <option key={e.id} value={e.id} disabled={!e.enabled}>
              {e.label}
            </option>
          ))}
        </select>
        <div className="hint mt-2">
          {(() => {
            const sel = ve.engines.find((e) => e.id === cur);
            if (!sel) return null;
            if (sel.ready) return "已就绪，直接可用。";
            if (sel.free) return "需配置本地服务地址（Chatterbox/Kokoro 要先起服务）。";
            return "需去官网申请口令，填在下方，保存后可用。";
          })()}
        </div>
        {/* 非免费引擎需要填口令 */}
        {(() => {
          const sel = ve.engines.find((e) => e.id === cur);
          if (!sel || sel.free) return null;
          return (
            <div className="mt-3">
              <FieldLabel>
                服务口令（{sel.label}）
                {sel.ready && !apiKey && ve.api_key_masked && (
                  <span className="ml-2 text-xs font-normal text-green-600">
                    已填 {ve.api_key_masked}
                  </span>
                )}
                {sel.api_key_url && (
                  <button
                    type="button"
                    onClick={() => openExternalUrl(sel.api_key_url ?? "")}
                    className="ml-2 text-xs font-normal text-primary hover:underline"
                  >
                    去官网获取口令 ↗
                  </button>
                )}
              </FieldLabel>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => {
                  setApiKey(e.target.value);
                  setDirty(true);
                }}
                placeholder={sel.ready ? (ve.api_key_masked || "已配置，留空不改") : "去官网申请，粘贴到这里"}
                className="w-full rounded-xl border-[1.5px] border-line bg-white px-3.5 py-2.5 text-sm outline-none focus:border-primary"
              />
              <div className="hint mt-1">
                {sel.ready ? "已配置口令，保存后生效。" : "还没配置口令，填上后点保存。"}
              </div>
            </div>
          );
        })()}
        <div className="flex items-center gap-2.5 mt-4">
          <Button onClick={() => saveM.mutate()} disabled={saveM.isPending || !dirty}>
            {saveM.isPending && <Loader2 size={15} className="animate-spin" />}
            保存
          </Button>
          <Button variant="outline" onClick={preview} disabled={previewing}>
            {previewing ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
            试音
          </Button>
          <audio ref={audioRef} className="hidden" />
          {previewErr && <span className="text-sm text-red-500">{previewErr}</span>}
        </div>

        {/* 声音克隆服务（附录 B-3：云端链路，起步档 VoxCPM 云 API） */}
        <div className="mt-6 pt-5 border-t border-line">
          <div className="text-sm font-extrabold mb-1">声音克隆服务</div>
          <div className="hint mb-3">「我的声音」克隆走云端，不占你电脑资源，成本约分/毛级。</div>
          <FieldLabel>服务商</FieldLabel>
          <select
            value={cloneProvider || ve.clone.provider}
            onChange={(e) => {
              setCloneProvider(e.target.value);
              setCloneDirty(true);
            }}
            className="w-full rounded-xl border-[1.5px] border-line bg-white px-3.5 py-2.5 text-sm outline-none focus:border-primary"
          >
            {ve.clone.providers.map((p) => (
              <option key={p.id} value={p.id} disabled={!p.enabled}>
                {p.label}
              </option>
            ))}
          </select>
          {(cloneProvider || ve.clone.provider) === "mimo" ? (
            <div className="hint mt-3">
              使用声音引擎里配置的小米 MiMo 口令，无需单独填写。克隆走云端，不占你电脑资源。
            </div>
          ) : (
          <div className="grid grid-cols-2 gap-4 mt-3">
            <div className="col-span-2">
              <FieldLabel>
                服务口令
                {ve.clone.has_api_key && !cloneKey && (
                  <span className="ml-2 text-xs font-normal text-green-600">
                    已填 {ve.clone.api_key_masked || `尾号 ${ve.clone.api_key_tail}`}，不改请留空
                  </span>
                )}
                {(() => {
                  const sel = ve.clone.providers.find((p) => p.id === (cloneProvider || ve.clone.provider));
                  return sel?.api_key_url ? (
                    <button
                      type="button"
                      onClick={() => openExternalUrl(sel.api_key_url ?? "")}
                      className="ml-2 text-xs font-normal text-primary hover:underline"
                    >
                      去官网获取口令 ↗
                    </button>
                  ) : null;
                })()}
              </FieldLabel>
              <Input
                type="password"
                value={cloneKey}
                onChange={(e) => {
                  setCloneKey(e.target.value);
                  setCloneDirty(true);
                }}
                placeholder={ve.clone.has_api_key ? (ve.clone.api_key_masked || "已保存，留空不修改") : `粘贴 ${cloneSelShortLabel} 服务口令`}
              />
            </div>
            <div>
              <FieldLabel>模型</FieldLabel>
              <Input
                value={cloneDirty ? cloneModel : ve.clone.model_id}
                onChange={(e) => {
                  setCloneModel(e.target.value);
                  setCloneDirty(true);
                }}
                placeholder="默认模型"
              />
            </div>
            <div>
              <FieldLabel>服务地址</FieldLabel>
              <Input
                value={cloneDirty ? cloneBaseUrl : ve.clone.base_url}
                onChange={(e) => {
                  setCloneBaseUrl(e.target.value);
                  setCloneDirty(true);
                }}
                placeholder="默认地址"
              />
            </div>
          </div>
          )}
          {cloneDirty && (
            <div className="mt-3">
              <Button onClick={() => saveCloneM.mutate()} disabled={saveCloneM.isPending}>
                {saveCloneM.isPending && <Loader2 size={15} className="animate-spin" />}
                保存克隆配置
              </Button>
            </div>
          )}
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 素材服务 ---------------- */
function MaterialCard() {
  const qc = useQueryClient();
  const { data } = useSettings();
  const [keys, setKeys] = useState<Record<string, string>>({});
  const [dirty, setDirty] = useState(false);

  const saveM = useMutation({
    mutationFn: () => {
      const body: Record<string, string> = {};
      for (const [k, v] of Object.entries(keys)) if (v) body[`${k}_api_keys`] = v;
      return put("/api/settings/material", body);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setKeys({});
      setDirty(false);
    },
  });

  if (!data?.material) return null;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Image} title="素材服务" sub="找配图配视频用的图库（可选）" />
        <div className="grid grid-cols-1 gap-4">
          {data.material.sources.map((s) => (
            <div key={s.id}>
              <FieldLabel>
                {s.label}
                {s.has_key && !keys[s.id] && (
                  <span className="ml-2 text-xs font-normal text-green-600">
                    {s.api_key_masked ? `已填 ${s.api_key_masked}` : "已填写（不改请留空）"}
                  </span>
                )}
              </FieldLabel>
              <Input
                type="password"
                value={keys[s.id] ?? ""}
                onChange={(e) => {
                  setKeys((k) => ({ ...k, [s.id]: e.target.value }));
                  setDirty(true);
                }}
                placeholder={s.has_key ? (s.api_key_masked || "已保存，留空不修改") : "粘贴服务口令"}
              />
            </div>
          ))}
        </div>
        <div className="mt-4">
          <Button onClick={() => saveM.mutate()} disabled={saveM.isPending || !dirty}>
            {saveM.isPending && <Loader2 size={15} className="animate-spin" />}
            保存
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 界面 ---------------- */
function InterfaceCard() {
  const { lang, setLang } = useI18n();
  const qc = useQueryClient();
  const { data } = useSettings();
  const [hideLog, setHideLog] = useState<boolean | null>(null);

  const saveM = useMutation({
    mutationFn: () => put("/api/settings/interface", { hide_log: hideLog }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      setHideLog(null);
    },
  });

  const cur = hideLog ?? data?.interface.hide_log ?? false;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Globe} title="界面" sub="语言和显示偏好" />
        <FieldLabel>语言</FieldLabel>
        <div className="flex gap-2.5">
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
        </div>
        <div className="flex items-center justify-between mt-4">
          <div>
            <div className="text-sm font-bold">显示运行日志</div>
            <div className="text-ink-mute text-xs mt-0.5">关掉后界面更清爽</div>
          </div>
          <button
            onClick={() => setHideLog(!cur)}
            className={cn(
              "w-11 h-6 rounded-full transition-colors relative",
              !cur ? "bg-primary" : "bg-line",
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 w-5 h-5 rounded-full bg-white shadow transition-all",
                !cur ? "left-[22px]" : "left-0.5",
              )}
            />
          </button>
        </div>
        {hideLog !== null && (
          <div className="mt-4">
            <Button onClick={() => saveM.mutate()} disabled={saveM.isPending}>
              {saveM.isPending && <Loader2 size={15} className="animate-spin" />}
              保存
            </Button>
          </div>
        )}
      </CardBody>
    </Card>
  );
}

/* ---------------- 口令备份 ---------------- */
function KeyBackupCard() {
  const qc = useQueryClient();
  const { data } = useSettings();
  const fileRef = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState("");
  const [working, setWorking] = useState(false);
  const count = data?.key_backup.key_count ?? 0;

  const doImport = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setWorking(true);
    setMsg("");
    try {
      const form = new FormData();
      form.append("file", files[0]);
      const r = await postForm<{ restored: number }>("/api/settings/key-backup/import", form);
      setMsg(`已恢复 ${r.restored} 个口令`);
      qc.invalidateQueries({ queryKey: ["settings"] });
    } catch (e) {
      setMsg(e instanceof ApiError ? e.message : "导入失败，请稍后重试");
    } finally {
      setWorking(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <Card>
      <CardBody>
        <CardTitle icon={ShieldCheck} title="口令备份" sub="换电脑时把服务口令带走" />
        <div className="text-sm text-ink-soft">
          当前已保存 <span className="font-extrabold text-ink">{count}</span> 个口令配置项。
        </div>
        <div className="text-xs text-amber-600 mt-1.5">
          备份文件含敏感口令，请妥善保管，不要发给他人。
        </div>
        <div className="flex items-center gap-2.5 mt-4">
          <Button
            variant="outline"
            disabled={count === 0 || working}
            onClick={async () => {
              setMsg("");
              try {
                await downloadFile("/api/settings/key-backup/export", "inzir-keys.json");
                setMsg("备份已导出，请妥善保管");
              } catch (e) {
                setMsg(e instanceof ApiError ? e.message : "导出失败，请稍后重试");
              }
            }}
          >
            <Download size={15} />
            导出备份
          </Button>
          <input
            ref={fileRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => doImport(e.target.files)}
          />
          <Button variant="outline" disabled={working} onClick={() => fileRef.current?.click()}>
            {working ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
            导入备份
          </Button>
          {msg && <span className="text-sm text-ink-soft">{msg}</span>}
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 缓存 ---------------- */
function CacheCard() {
  const qc = useQueryClient();
  const { data } = useSettings();
  const [cleaning, setCleaning] = useState(false);
  const [msg, setMsg] = useState("");
  const cache = data?.cache;

  const clean = async (olderThanDays: number | null) => {
    setCleaning(true);
    setMsg("");
    try {
      const r = await post<{ removed: number }>("/api/settings/cache/clean", {
        older_than_days: olderThanDays,
      });
      setMsg(`清理了 ${r.removed} 个文件`);
      qc.invalidateQueries({ queryKey: ["settings"] });
    } catch (e) {
      setMsg(e instanceof ApiError ? e.message : "清理失败，请稍后重试");
    } finally {
      setCleaning(false);
    }
  };

  if (!cache) return null;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Database} title="缓存" sub="素材缓存占用与清理" />
        <div className="grid grid-cols-3 gap-3 text-center">
          <div className="rounded-2xl bg-canvas p-4">
            <div className="text-xl font-extrabold">{cache.file_count}</div>
            <div className="text-xs text-ink-mute mt-1">缓存文件</div>
          </div>
          <div className="rounded-2xl bg-canvas p-4">
            <div className="text-xl font-extrabold">{cache.total_size_human}</div>
            <div className="text-xs text-ink-mute mt-1">占用空间</div>
          </div>
          <div className="rounded-2xl bg-canvas p-4">
            <div className="text-xl font-extrabold">30 天</div>
            <div className="text-xs text-ink-mute mt-1">默认保留</div>
          </div>
        </div>
        <div className="flex items-center gap-2.5 mt-4">
          <Button variant="outline" disabled={cleaning} onClick={() => clean(30)}>
            {cleaning ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />}
            清理 30 天前的
          </Button>
          <Button variant="outline" disabled={cleaning} onClick={() => clean(null)}>
            全部清理
          </Button>
          {msg && <span className="text-sm text-ink-soft">{msg}</span>}
        </div>
      </CardBody>
    </Card>
  );
}

/* ---------------- 诊断 ---------------- */
function DiagnosticsCard() {
  const { data } = useSettings();
  const [msg, setMsg] = useState("");
  const d = data?.diagnostics;
  if (!d) return null;
  return (
    <Card>
      <CardBody>
        <CardTitle icon={Stethoscope} title="诊断" sub="出问题时把这些发给我们" />
        <div className="text-sm text-ink-soft space-y-1.5">
          <div>
            版本：<span className="font-bold text-ink">v{d.version}</span>
          </div>
          <div>
            历史任务：<span className="font-bold text-ink">{d.tasks_total}</span> 条
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2.5">
          <Button
            variant="outline"
            onClick={async () => {
              setMsg("");
              try {
                await downloadFile("/api/settings/diagnostics/export", "inzir-diagnostics.log");
                setMsg("诊断日志已导出");
              } catch (e) {
                setMsg(e instanceof ApiError ? e.message : "导出失败，请稍后重试");
              }
            }}
          >
            <Download size={15} />
            导出诊断日志
          </Button>
          {msg && <span className="text-sm text-ink-soft">{msg}</span>}
        </div>
      </CardBody>
    </Card>
  );
}

export function Settings() {
  const nav = useNavigate();

  const shortcuts = [
    { to: "/shops", icon: Store, title: "我的店铺", desc: "店铺信息填一次一直用" },
    { to: "/voice", icon: Mic, title: "音色选择", desc: "选一个默认声音" },
  ];

  return (
    <div>
      <PageHeader title="设置" sub="不常用的都在这里" backTo="/" />

      <div className="text-[15px] font-extrabold mt-6 mb-3">AI 服务</div>
      <LlmCard />

      <div className="text-[15px] font-extrabold mt-6 mb-3">软件授权</div>
      <LicenseCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">发布账号</div>
      <PublishAccounts />

      <div className="text-[15px] font-extrabold mt-8 mb-3">声音引擎</div>
      <VoiceEngineCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">素材服务</div>
      <MaterialCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">智能体 API</div>
      <AgentApiCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">界面</div>
      <InterfaceCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">口令备份</div>
      <KeyBackupCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">缓存</div>
      <CacheCard />

      <div className="text-[15px] font-extrabold mt-8 mb-3">诊断</div>
      <DiagnosticsCard />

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
            <div className="font-extrabold text-[15px]">引知智影</div>
            <div className="text-ink-mute text-[13px] mt-0.5">
              桌面版 · 视频引擎与之前完全一致
            </div>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
