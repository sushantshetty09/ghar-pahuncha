import { StrictMode, Suspense, lazy } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { MotionConfig } from "framer-motion";
import Home from "./pages/Home";
import { registerNotificationWorker } from "./lib/notifications";
import "./index.css";

// The home page loads first; the app's screens load when they are opened.
const Board = lazy(() => import("./pages/Board"));
const Join = lazy(() => import("./pages/Join"));
const Preview = lazy(() => import("./pages/Preview"));
const Start = lazy(() => import("./pages/Start"));

registerNotificationWorker();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <Suspense fallback={<div className="h-dvh bg-night-950" />}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/start" element={<Start />} />
            <Route path="/join" element={<Join />} />
            <Route path="/g/:groupId" element={<Board />} />
            <Route path="/preview" element={<Preview />} />
            <Route path="*" element={<Home />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </MotionConfig>
  </StrictMode>,
);
