import { Route, Routes, useLocation } from "react-router-dom";
import { Sidebar } from "./components/Sidebar";
import ActiveRunsPage from "./pages/ActiveRunsPage";
import AnswerDetailPage from "./pages/AnswerDetailPage";
import AnswersPage from "./pages/AnswersPage";
import ArmsPage from "./pages/ArmsPage";
import DashboardPage from "./pages/DashboardPage";
import ExperimentArmDetailPage from "./pages/ExperimentArmDetailPage";
import ExperimentDetailPage from "./pages/ExperimentDetailPage";
import ExperimentsPage from "./pages/ExperimentsPage";
import InfoPage from "./pages/InfoPage";
import PoorTasksPage from "./pages/PoorTasksPage";
import RunsPage from "./pages/RunsPage";

export default function App() {
  const location = useLocation();
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="main-content">
        <div className="content-area" key={location.pathname}>
          <Routes>
            <Route path="/" element={<ExperimentsPage />} />
            <Route path="/active" element={<ActiveRunsPage />} />
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/experiments" element={<ExperimentsPage />} />
            <Route path="/experiments/:experiment/arms/:arm" element={<ExperimentArmDetailPage />} />
            <Route path="/experiments/:experiment" element={<ExperimentDetailPage />} />
            <Route path="/info" element={<InfoPage />} />
            <Route path="/runs" element={<RunsPage />} />
            <Route path="/arms" element={<ArmsPage />} />
            <Route path="/answers" element={<AnswersPage />} />
            <Route path="/answers/:runId/:taskIndex" element={<AnswerDetailPage />} />
            <Route path="/poor-tasks" element={<PoorTasksPage />} />
          </Routes>
        </div>
      </div>
    </div>
  );
}
