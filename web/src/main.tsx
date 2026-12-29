import "@fontsource-variable/ibm-plex-sans/wght.css";
import "@fontsource/atkinson-hyperlegible/400.css";
import "@fontsource/atkinson-hyperlegible/700.css";
import "@fontsource/ibm-plex-mono/400.css";
import "./base.css";
import "./app.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { Shell } from "./Shell";
import { DisplaySettings } from "./pages/DisplaySettings";
import { Activity } from "./pages/Activity";
import { Cards } from "./pages/Cards";
import { DocumentPage } from "./pages/Document";
import { Library } from "./pages/Library";
import { Search } from "./pages/Search";
import { Suggestions } from "./pages/Suggestions";
import { Missing } from "./ui";

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 2000 } } });
const root = document.getElementById("root");
if (!root) throw new Error("The page is missing its root element");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<Cards />} />
            <Route path="search" element={<Search />} />
            <Route path="library" element={<Library />} />
            <Route path="library/:id" element={<DocumentPage />} />
            <Route path="suggestions" element={<Suggestions />} />
            <Route path="activity" element={<Activity />} />
            <Route path="display" element={<DisplaySettings />} />
            <Route path="*" element={<Missing />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
