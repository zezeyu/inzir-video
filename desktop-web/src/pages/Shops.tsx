import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pencil, Plus, Store, Trash2 } from "lucide-react";
import { useState } from "react";
import { PageHeader } from "../components/PageHeader";
import { Button } from "../components/ui/button";
import { Card, CardBody } from "../components/ui/card";
import { Input, Textarea } from "../components/ui/input";
import { ApiError, del, get, post, put } from "../lib/api";

interface Shop {
  id: string;
  name: string;
  industry: string;
  city: string;
  main_business: string;
  target_customer: string;
  selling_points: string[];
  brand_tone: string;
  default_cta: string;
  contact: string;
}

const EMPTY: Shop = {
  id: "",
  name: "",
  industry: "",
  city: "",
  main_business: "",
  target_customer: "",
  selling_points: [],
  brand_tone: "",
  default_cta: "",
  contact: "",
};

const FIELDS: Array<{
  key: keyof Shop;
  label: string;
  placeholder: string;
  textarea?: boolean;
}> = [
  { key: "name", label: "店铺名称", placeholder: "例：老王装修" },
  { key: "industry", label: "做什么生意", placeholder: "例：装修公司" },
  { key: "city", label: "所在城市", placeholder: "例：北京" },
  { key: "main_business", label: "主营业务", placeholder: "例：工地巡检、全屋装修" },
  { key: "target_customer", label: "想吸引什么样的顾客", placeholder: "例：30~45 岁要装修的业主" },
  { key: "selling_points", label: "拿得出手的卖点", placeholder: "一行一个，例如：\n十年老师傅带队\n工地每天拍照汇报", textarea: true },
  { key: "brand_tone", label: "说话的风格", placeholder: "例：实在、不忽悠" },
  { key: "default_cta", label: "结尾常说的一句话", placeholder: "例：需要装修私信我" },
  { key: "contact", label: "联系方式", placeholder: "例：微信 138xxxx" },
];

function ShopForm({
  initial,
  onDone,
}: {
  initial: Shop;
  onDone: () => void;
}) {
  const [form, setForm] = useState<Shop>(initial);
  const [error, setError] = useState("");
  const isNew = !initial.id;
  // 卖点输入框存原文（空格/空行照打），只在保存时按行清洗。
  // 之前 onChange 里直接 split+trim+filter，导致空格打不出来、回车换不动。
  const [pointsText, setPointsText] = useState(
    (initial.selling_points ?? []).join("\n"),
  );

  const saveM = useMutation({
    mutationFn: async () => {
      const payload = {
        ...form,
        selling_points: pointsText
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean),
      };
      if (isNew) return post("/api/shops", payload);
      return put(`/api/shops/${form.id}`, payload);
    },
    onSuccess: onDone,
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : "保存失败，请稍后重试"),
  });

  const set = (key: keyof Shop, value: string | string[]) =>
    setForm((f) => ({ ...f, [key]: value }));

  return (
    <Card className="mt-5">
      <CardBody>
        <div className="text-[17px] font-extrabold mb-1">
          {isNew ? "新建店铺" : "修改店铺"}
        </div>
        <div className="hint mb-5">
          填一次就行，以后做视频会自动带上这些信息。
        </div>
        <div className="grid grid-cols-2 gap-4">
          {FIELDS.map((f) => (
            <div
              key={f.key}
              className={f.textarea || f.key === "name" ? "col-span-2" : ""}
            >
              <label className="text-sm font-bold block mb-1.5">{f.label}</label>
              {f.textarea ? (
                <Textarea
                  rows={3}
                  value={pointsText}
                  onChange={(e) => setPointsText(e.target.value)}
                  placeholder={f.placeholder}
                />
              ) : (
                <Input
                  value={form[f.key] as string}
                  onChange={(e) => set(f.key, e.target.value)}
                  placeholder={f.placeholder}
                />
              )}
            </div>
          ))}
        </div>
        {error && (
          <div className="mt-4 rounded-xl bg-red-50 text-red-600 text-sm px-4 py-3">
            {error}
          </div>
        )}
        <div className="flex gap-2.5 mt-6">
          <Button
            onClick={() => saveM.mutate()}
            disabled={saveM.isPending || !form.name.trim()}
          >
            {saveM.isPending && <Loader2 size={15} className="animate-spin" />}
            保存
          </Button>
          <Button variant="ghost" onClick={onDone}>
            取消
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}

export function Shops() {
  const [editing, setEditing] = useState<Shop | null>(null);
  const [creating, setCreating] = useState(false);
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["shops"],
    queryFn: () => get<Shop[]>("/api/shops"),
  });
  const delM = useMutation({
    mutationFn: (id: string) => del(`/api/shops/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["shops"] }),
  });

  const shops = q.data ?? [];
  const done = () => {
    setEditing(null);
    setCreating(false);
    qc.invalidateQueries({ queryKey: ["shops"] });
  };

  return (
    <div>
      <PageHeader
        title="我的店铺"
        sub="填一次就行，以后做视频一直能用"
        backTo="/"
      />
      <div className="flex justify-end mt-5">
        <Button size="sm" onClick={() => { setCreating(true); setEditing(null); }}>
          <Plus size={15} />
          新建店铺
        </Button>
      </div>

      {(creating || editing) && (
        <ShopForm initial={editing ?? EMPTY} onDone={done} />
      )}

      {q.isLoading ? (
        <div className="flex items-center gap-2 text-ink-mute text-sm py-16 justify-center">
          <Loader2 className="animate-spin" size={16} />
          正在加载…
        </div>
      ) : shops.length === 0 && !creating ? (
        <Card className="mt-5">
          <CardBody className="p-10 text-center text-ink-mute text-sm">
            还没有店铺信息，点右上角新建一个吧
          </CardBody>
        </Card>
      ) : (
        <div className="grid grid-cols-2 gap-4 mt-5">
          {shops.map((s) => (
            <Card key={s.id}>
              <CardBody>
                <div className="flex items-start gap-3.5">
                  <div className="w-11 h-11 rounded-[13px] bg-primary-tint flex items-center justify-center shrink-0">
                    <Store className="text-primary" size={22} />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-extrabold text-[15px]">{s.name}</div>
                    <div className="text-ink-mute text-[13px] mt-1">
                      {[s.industry, s.city].filter(Boolean).join(" · ") || "—"}
                    </div>
                    {s.selling_points?.length > 0 && (
                      <div className="text-ink-soft text-[13px] mt-2 line-clamp-2">
                        {s.selling_points.join("、")}
                      </div>
                    )}
                  </div>
                </div>
                <div className="flex gap-2 mt-4">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => { setEditing(s); setCreating(false); }}
                  >
                    <Pencil size={14} />
                    修改
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    className="!text-red-600 !border-red-200 hover:!bg-red-50"
                    onClick={() => {
                      if (confirm(`确定删除「${s.name}」吗？`)) delM.mutate(s.id);
                    }}
                  >
                    <Trash2 size={14} />
                    删除
                  </Button>
                </div>
              </CardBody>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
