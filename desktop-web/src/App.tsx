import { Route, Routes } from "react-router-dom";
import { PageHeader } from "./components/PageHeader";
import { Sidebar } from "./components/Sidebar";
import { Home } from "./pages/Home";
import { Materials } from "./pages/Materials";
import { Progress } from "./pages/Progress";
import { Result } from "./pages/Result";
import { Settings } from "./pages/Settings";
import { Shops } from "./pages/Shops";
import { VoicePage } from "./pages/Voice";
import { Wizard } from "./pages/Wizard";
import { Works } from "./pages/Works";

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
          <Route path="/works" element={<Works />} />
          <Route path="/materials" element={<Materials />} />
          <Route path="/shops" element={<Shops />} />
          <Route path="/voice" element={<VoicePage />} />
          <Route path="/settings" element={<Settings />} />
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
