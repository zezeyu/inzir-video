import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Check,
  Flame,
  Loader2,
  Search,
  Sparkles,
} from "lucide-react";
import { PageHeader } from "../components/PageHeader";
import { Card, CardBody } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { ApiError, post } from "../lib/api";
import { useWizard } from "../lib/wizard";
import { cn } from "../lib/utils";

interface TrendPost {
  id: string;
  title: string;
  content: string;
  platform: string;
  account: string;
  hook: string;
  reason: string;
}

export function Trending() {
  const nav = useNavigate();
  const setWizard = useWizard((s) => s.set);

  const [keyword, setKeyword] = useState("");
  const [posts, setPosts] = useState<TrendPost[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [draft, setDraft] = useState("");
  const [fetching, setFetching] = useState(false);
  const [rewriting, setRewriting] = useState(false);
  const [error, setError] = useState("");
  const draftRef = useRef<HTMLDivElement>(null);

  // 改写完成后自动滚动到文案编辑器
  useEffect(() => {
    if (draft && draftRef.current) {
      draftRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [draft]);

  const fetchPosts = async () => {
    const kw = keyword.trim();
    if (!kw) {
      setError("先输入一个关键词，比如你卖什么");
      return;
    }
    setFetching(true);
    setError("");
    setDraft("");
    setSelected(new Set());
    try {
      const data = await post<{ posts: TrendPost[] }>("/api/trending/fetch", {
        keyword: kw,
        count: 5,
      });
      setPosts(data.posts ?? []);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "爆款没抓到，检查网络后重试");
    } finally {
      setFetching(false);
    }
  };

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const rewrite = async (ids?: Set<string>) => {
    const kw = keyword.trim();
    const target = ids ?? selected;
    const picked = posts.filter((p) => target.has(p.id));
    if (picked.length === 0) return;
    setRewriting(true);
    setError("");
    try {
      const data = await post<{ script: string }>("/api/trending/rewrite", {
        keyword: kw,
        posts: picked,
      });
      setDraft(data.script ?? "");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "改写失败，稍后重试");
    } finally {
      setRewriting(false);
    }
  };

  const goGenerate = () => {
    const script = draft.trim();
    if (!script) {
      setError("文案是空的，先改写或手动写一段");
      return;
    }
    setWizard({ script });
    nav("/create");
  };

  return (
    <div>
      <PageHeader
        title="一键追爆款"
        sub="找同行爆款，改成你自己的文案"
        backTo="/"
      />

      {/* 关键词搜索 */}
      <Card className="mt-5">
        <CardBody>
          <div className="flex gap-2.5">
            <Input
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && fetchPosts()}
              placeholder="输入关键词，比如：汽车托运、海鲜、民宿"
              className="flex-1"
            />
            <Button onClick={fetchPosts} disabled={fetching}>
              {fetching ? (
                <Loader2 size={15} className="animate-spin" />
              ) : (
                <Search size={15} />
              )}
              找爆款
            </Button>
          </div>
          {error && (
            <div className="mt-2.5 text-red-500 text-[13px]">{error}</div>
          )}
        </CardBody>
      </Card>

      {/* 爆款卡片列表 */}
      {posts.length > 0 && (
        <div className="mt-5">
          <div className="text-[15px] font-extrabold mb-3 flex items-center gap-2">
            <Flame size={16} className="text-primary" />
            同行爆款
            <span className="text-[12px] font-normal text-ink-mute">
              挑中意的，多选也行
            </span>
          </div>
          <div className="grid grid-cols-1 gap-3.5">
            {posts.map((p) => {
              const sel = selected.has(p.id);
              return (
                <Card
                  key={p.id}
                  className={cn(
                    "transition-all",
                    sel && "ring-2 ring-primary ring-offset-2 ring-offset-canvas",
                  )}
                >
                  <CardBody>
                    <div className="flex items-start justify-between gap-3">
                      <div className="font-bold text-[15px] flex-1">{p.title}</div>
                      <div className="flex gap-2 shrink-0">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setSelected(new Set([p.id]));
                            rewrite(new Set([p.id]));
                          }}
                          disabled={rewriting}
                          title="直接改写这一条"
                        >
                          <Sparkles size={14} />
                          改写
                        </Button>
                        <Button
                          variant={sel ? "primary" : "outline"}
                          size="sm"
                          onClick={() => toggle(p.id)}
                        >
                          {sel && <Check size={14} />}
                          {sel ? "已选" : "选它"}
                        </Button>
                      </div>
                    </div>
                    <div className="flex gap-2 mt-2">
                      {p.platform && (
                        <span className="text-[11px] font-bold text-ink-mute bg-canvas rounded-full px-2.5 py-0.5">
                          {p.platform}
                        </span>
                      )}
                      {p.account && (
                        <span className="text-[11px] font-bold text-ink-soft bg-canvas rounded-full px-2.5 py-0.5">
                          @{p.account}
                        </span>
                      )}
                      {p.hook && (
                        <span className="text-[11px] font-bold text-primary bg-primary-tint rounded-full px-2.5 py-0.5">
                          {p.hook}
                        </span>
                      )}
                    </div>
                    <div className="mt-2.5 text-[13.5px] leading-relaxed text-ink-soft whitespace-pre-wrap">
                      {p.content}
                    </div>
                    {p.reason && (
                      <div className="mt-2.5 text-[12.5px] text-ink-mute leading-relaxed">
                        为什么火：{p.reason}
                      </div>
                    )}
                  </CardBody>
                </Card>
              );
            })}
          </div>
        </div>
      )}

      {/* 草稿编辑器 */}
      {draft && (
        <Card className="mt-5" ref={draftRef as never}>
          <CardBody>
            <div className="text-[15px] font-extrabold mb-3 flex items-center gap-2">
              <Sparkles size={16} className="text-primary" />
              改写好的文案
              <span className="text-[12px] font-normal text-ink-mute">
                可以直接改，改完去生成
              </span>
            </div>
            {/* 快速切换：换别的爆款重新改写 */}
            {posts.length > 1 && (
              <div className="mb-3 flex flex-wrap gap-2">
                <span className="text-[12px] text-ink-mute py-1.5">换一条试试：</span>
                {posts.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => {
                      setSelected(new Set([p.id]));
                      rewrite(new Set([p.id]));
                    }}
                    disabled={rewriting}
                    className={cn(
                      "text-[12px] px-3 py-1.5 rounded-full border transition-colors flex items-center gap-1",
                      selected.has(p.id) && draft
                        ? "border-primary bg-primary-tint text-primary font-bold"
                        : "border-line text-ink-soft hover:border-primary/50",
                      rewriting && "opacity-60",
                    )}
                    title={p.title}
                  >
                    {rewriting && selected.has(p.id) ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : null}
                    {p.title.slice(0, 10)}{p.title.length > 10 ? "…" : ""}
                  </button>
                ))}
              </div>
            )}
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={8}
              className="w-full rounded-xl border-[1.5px] border-line bg-white px-4 py-3 text-[14px] leading-relaxed outline-none focus:border-primary/50 resize-y"
            />
            <div className="mt-4 flex justify-end">
              <Button onClick={goGenerate} size="lg">
                去生成视频
                <ArrowRight size={16} />
              </Button>
            </div>
          </CardBody>
        </Card>
      )}

      {/* 吸底操作栏：选中后常驻可见，不用滚动找按钮 */}
      {selected.size > 0 && !draft && (
        <div className="fixed bottom-0 left-60 right-0 z-30 bg-white/95 backdrop-blur border-t border-line px-6 py-3.5 flex items-center justify-between shadow-[0_-4px_20px_rgba(0,0,0,0.06)]">
          <div className="text-[14px] text-ink-soft">
            已选 <span className="font-extrabold text-primary">{selected.size}</span> 条爆款
          </div>
          <Button onClick={() => rewrite()} disabled={rewriting} size="lg">
            {rewriting ? (
              <Loader2 size={16} className="animate-spin" />
            ) : (
              <Sparkles size={16} />
            )}
            {rewriting ? "改写中…" : "AI 改写"}
          </Button>
        </div>
      )}
    </div>
  );
}
