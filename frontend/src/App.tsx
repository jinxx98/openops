import { QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router";
import { RequireAuth } from "./components/RequireAuth";
import { Shell } from "./components/Shell";
import { AlertsPage } from "./features/alerts/AlertsPage";
import { LoginPage } from "./features/auth/LoginPage";
import { EventsPage } from "./features/events/EventsPage";
import { Overview } from "./features/servers/Overview";
import { ServerDetailPage } from "./features/servers/ServerDetail";
import { ServerList } from "./features/servers/ServerList";
import { createQueryClient } from "./queryClient";
import { ThemeProvider } from "./ThemeProvider";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireAuth />}>
        <Route element={<Shell />}>
          <Route index element={<Overview />} />
          <Route path="servers" element={<ServerList />} />
          <Route path="servers/:id" element={<ServerDetailPage />} />
          <Route path="alerts" element={<AlertsPage />} />
          <Route path="events" element={<EventsPage />} />
        </Route>
      </Route>
    </Routes>
  );
}

export default function App() {
  const [client] = useState(createQueryClient);
  return (
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
