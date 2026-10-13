import { Route, Routes } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import { Home } from "./pages/Home";
import { Materials } from "./pages/Materials";
import { Progress } from "./pages/Progress";
import { Result } from "./pages/Result";
import { Settings } from "./pages/Settings";
import { Shops } from "./pages/Shops";
import { Trending } from "./pages/Trending";
import { VoicePage } from "./pages/Voice";
import { Wizard } from "./pages/Wizard";
import { Works } from "./pages/Works";
import DigitalHuman from "./pages/DigitalHuman";

export default function App() {
  return (
    <div className="flex min-h-screen">
      <Sidebar />
      <main className="flex-1 px-10 py-8 max-w-[1240px]">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/create" element={<Wizard />} />
          <Route path="/viral" element={<Trending />} />
          <Route path="/trending" element={<Trending />} />
          <Route path="/works" element={<Works />} />
          <Route path="/materials" element={<Materials />} />
          <Route path="/shops" element={<Shops />} />
          <Route path="/voice" element={<VoicePage />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/digital-human" element={<DigitalHuman />} />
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
