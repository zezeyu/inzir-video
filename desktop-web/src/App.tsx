import { Route, Routes } from "react-router-dom";
import { PageHeader } from "./components/PageHeader";
import { Sidebar } from "./components/Sidebar";
import { Home } from "./pages/Home";
import { Progress } from "./pages/Progress";
import { Result } from "./pages/Result";
import { Wizard } from "./pages/Wizard";

function Stub({ title, sub }: { title: string; sub?: string }) {
  return (
    <div>
      <PageHeader title={title} sub={sub} backTo="/" />
      <div className="card p-10 text-center text-ink-mute text-sm mt-5">
        界面即将到来
      </div>
    </div>
  );
}

export default function App() {
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 px-10 py-8 max-w-[1240px]">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/create" element={<Wizard />} />
          <Route
            path="/viral"
            element={<Stub title="一键追爆款" sub="挑条同行爆款，换成你的内容" />}
          />
          <Route
            path="/works"
            element={<Stub title="我的作品" sub="做好的视频都在这里" />}
          />
          <Route
            path="/materials"
            element={<Stub title="我的素材" sub="你上传的实拍视频、照片和店招" />}
          />
          <Route
            path="/shops"
            element={<Stub title="我的店铺" sub="填一次就行，以后做视频一直能用" />}
          />
          <Route
            path="/voice"
            element={<Stub title="音色选择" sub="选一个默认声音，做视频时自动用它" />}
          />
          <Route
            path="/settings"
            element={<Stub title="设置" sub="不常用的都在这里" />}
          />
          <Route
            path="/progress/:taskId"
            element={<Progress />}
          />
          <Route path="/result/:taskId" element={<Result />} />
        </Routes>
      </main>
    </div>
  );
}
