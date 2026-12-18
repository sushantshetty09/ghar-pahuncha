import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { MotionConfig } from "framer-motion";
import Board from "./pages/Board";
import Join from "./pages/Join";
import Landing from "./pages/Landing";
import Preview from "./pages/Preview";
import Start from "./pages/Start";
import { registerNotificationWorker } from "./lib/notifications";
import "./index.css";

registerNotificationWorker();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/start" element={<Start />} />
          <Route path="/join" element={<Join />} />
          <Route path="/g/:groupId" element={<Board />} />
          <Route path="/preview" element={<Preview />} />
          <Route path="*" element={<Landing />} />
        </Routes>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
);
